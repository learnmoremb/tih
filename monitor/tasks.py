"""
Celery tasks — each file event is processed asynchronously so the
watchdog thread never blocks waiting for I/O (DB writes, email, etc.).
"""
import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

logger = logging.getLogger('monitor')


@shared_task(bind=True, max_retries=3, default_retry_delay=5)
def process_file_event(self, event_type: str, src_path: str, dest_path: str = ''):
    """
    Full pipeline for one file system event:
      1. Extract features
      2. Compare with baseline
      3. Run Random Forest classifier
      4. Persist FileEvent + Alert
      5. Notify (email + JSON log) + WebSocket push
      6. Auto-triage low-severity events
    """
    try:
        from monitor.ml.feature_extractor import (
            extract_features, compute_sha256, diff_with_baseline,
        )
        from monitor.ml import get_classifier
        from monitor.models import FileBaseline, FileEvent, Alert
        from monitor.notifications.email_notifier import send_alert_email
        from monitor.notifications.json_logger import log_event
        from monitor.websocket import broadcast_event

        features = extract_features(src_path, event_type)

        if event_type != 'deleted':
            features['sha256'] = compute_sha256(src_path)
        else:
            features['sha256'] = ''

        baseline = FileBaseline.objects.filter(file_path=src_path).first()
        features = diff_with_baseline(features, baseline)

        clf = get_classifier()
        is_malicious, confidence = clf.predict(features)

        severity = _determine_severity(is_malicious, confidence, features)

        event = FileEvent.objects.create(
            event_type=event_type,
            file_path=src_path,
            dest_path=dest_path,
            file_size=int(features['file_size_kb'] * 1024),
            sha256_hash=features.get('sha256', ''),
            entropy=features.get('entropy', 0.0),
            extension=_ext(src_path),
            is_malicious=is_malicious,
            confidence=confidence,
            severity=severity,
            classification_features=features,
        )

        log_event(event)
        broadcast_event(event)

        if is_malicious or severity in ('high', 'critical'):
            alert = Alert.objects.create(event=event)
            sent = send_alert_email(event)
            if sent:
                alert.email_sent = True
                alert.email_sent_at = timezone.now()
                alert.save(update_fields=['email_sent', 'email_sent_at'])
            logger.warning(
                'ALERT [%s] %s — conf=%.2f path=%s',
                severity.upper(), event_type, confidence, src_path,
            )
        else:
            # Auto-triage benign events immediately (reduces MTTD backlog)
            event.triaged = True
            event.triaged_at = timezone.now()
            event.triage_notes = f'Auto-triaged (benign, conf={confidence:.2f})'
            event.save(update_fields=['triaged', 'triaged_at', 'triage_notes'])

        # Update baseline for created/modified events
        if event_type in ('created', 'modified') and event_type != 'deleted':
            _update_baseline(src_path, features)

    except Exception as exc:
        logger.error('process_file_event failed for %s: %s', src_path, exc)
        raise self.retry(exc=exc)


@shared_task
def scheduled_integrity_scan():
    """
    Periodic full scan of all watched paths.
    Compares current file hashes against stored baselines.
    """
    from monitor.models import WatchedPath, FileBaseline, FileEvent, ScanReport
    from monitor.ml.feature_extractor import (
        compute_sha256, compute_entropy, extract_features,
    )
    from monitor.ml import get_classifier
    from monitor.notifications.json_logger import log_event
    import os

    started = timezone.now()
    scanned = 0
    anomalies = 0
    paths = list(WatchedPath.objects.filter(active=True).values_list('path', flat=True))

    for watch_path in paths:
        for root, _, files in os.walk(watch_path):
            for fname in files:
                full_path = os.path.join(root, fname)
                try:
                    current_hash = compute_sha256(full_path)
                    baseline = FileBaseline.objects.filter(file_path=full_path).first()
                    scanned += 1

                    if baseline and baseline.sha256_hash != current_hash:
                        features = extract_features(full_path, 'modified')
                        features['sha256'] = current_hash
                        features['hash_changed'] = 1

                        from monitor.ml import get_classifier
                        clf = get_classifier()
                        is_malicious, confidence = clf.predict(features)

                        event = FileEvent.objects.create(
                            event_type='modified',
                            file_path=full_path,
                            sha256_hash=current_hash,
                            entropy=features.get('entropy', 0),
                            is_malicious=is_malicious,
                            confidence=confidence,
                            severity=_determine_severity(is_malicious, confidence, features),
                            classification_features=features,
                        )
                        log_event(event)
                        anomalies += 1

                except (OSError, PermissionError):
                    pass

    ScanReport.objects.create(
        started_at=started,
        completed_at=timezone.now(),
        files_scanned=scanned,
        anomalies_found=anomalies,
        paths_covered=paths,
        summary={'scanned': scanned, 'anomalies': anomalies},
    )
    logger.info('Scan complete: %d files, %d anomalies', scanned, anomalies)


@shared_task
def bulk_delete_events(keep_path: str = ''):
    """
    Delete FileEvents (and their Alerts) outside keep_path using raw SQL
    so Django's per-row signal machinery doesn't time out the request.
    """
    from django.db import connection
    with connection.cursor() as cur:
        if keep_path:
            # Delete alerts whose event is outside keep_path
            cur.execute(
                "DELETE FROM monitor_alert WHERE event_id IN "
                "(SELECT id FROM monitor_fileevent WHERE file_path NOT LIKE %s)",
                [keep_path + '%'],
            )
            cur.execute(
                "DELETE FROM monitor_fileevent WHERE file_path NOT LIKE %s",
                [keep_path + '%'],
            )
        else:
            cur.execute("DELETE FROM monitor_alert")
            cur.execute("DELETE FROM monitor_fileevent")
    logger.info('bulk_delete_events complete, keep_path=%r', keep_path)


@shared_task
def retrain_classifier():
    """Retrain the RF model on all labelled FileEvent records in the DB."""
    from monitor.models import FileEvent
    from monitor.ml import get_classifier

    labelled = FileEvent.objects.exclude(is_malicious=None).values(
        'classification_features', 'is_malicious'
    )
    if labelled.count() < 20:
        logger.info('Not enough labelled data to retrain (need ≥ 20)')
        return

    feature_dicts = [r['classification_features'] for r in labelled]
    labels = [int(r['is_malicious']) for r in labelled]
    get_classifier().train(feature_dicts, labels)
    logger.info('Classifier retrained on %d samples', len(labels))


# ── helpers ──────────────────────────────────────────────────────────────────

def _determine_severity(is_malicious: bool, confidence: float, features: dict) -> str:
    if not is_malicious:
        return 'low'
    if confidence >= 0.90 or features.get('in_system32') or features.get('in_startup'):
        return 'critical'
    if confidence >= 0.75:
        return 'high'
    if confidence >= 0.50:
        return 'medium'
    return 'low'


def _ext(path: str) -> str:
    from pathlib import Path
    return Path(path).suffix.lower()


def _update_baseline(file_path: str, features: dict):
    from monitor.models import FileBaseline
    import os
    try:
        st = os.stat(file_path)
        FileBaseline.objects.update_or_create(
            file_path=file_path,
            defaults={
                'sha256_hash': features.get('sha256', ''),
                'file_size': st.st_size,
                'last_modified': timezone.datetime.fromtimestamp(
                    st.st_mtime, tz=timezone.utc
                ),
                'entropy': features.get('entropy', 0.0),
            },
        )
    except (OSError, PermissionError):
        pass
