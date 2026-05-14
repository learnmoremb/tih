import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings

logger = logging.getLogger('monitor')
_lock = threading.Lock()


def log_event(event) -> None:
    """Append a JSON line for every FileEvent to the JSONL log file."""
    record = {
        'timestamp': event.timestamp.isoformat(),
        'event_type': event.event_type,
        'file_path': event.file_path,
        'dest_path': event.dest_path or None,
        'severity': event.severity,
        'is_malicious': event.is_malicious,
        'confidence': event.confidence,
        'sha256': event.sha256_hash or None,
        'file_size_bytes': event.file_size,
        'entropy': event.entropy,
        'mime_type': event.mime_type or None,
        'owner': event.owner or None,
        'permissions': event.permissions or None,
        'features': event.classification_features,
        'triaged': event.triaged,
        'logged_at': datetime.now(tz=timezone.utc).isoformat(),
    }

    log_path: Path = settings.JSON_LOG_PATH
    with _lock:
        try:
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(record) + '\n')
        except OSError as exc:
            logger.error('JSON log write failed: %s', exc)


def get_recent_events(n: int = 100) -> list[dict]:
    """Read the last n lines from the JSONL log (newest last)."""
    log_path: Path = settings.JSON_LOG_PATH
    if not log_path.exists():
        return []
    try:
        with open(log_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        return [json.loads(l) for l in lines[-n:] if l.strip()]
    except (OSError, json.JSONDecodeError) as exc:
        logger.error('JSON log read failed: %s', exc)
        return []
