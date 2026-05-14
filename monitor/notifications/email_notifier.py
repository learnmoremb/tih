import logging
from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils import timezone

logger = logging.getLogger('monitor')


def send_alert_email(event) -> bool:
    """Send a formatted alert email for a malicious FileEvent."""
    recipients = [r for r in settings.ALERT_RECIPIENTS if r]
    if not recipients:
        logger.warning('No ALERT_RECIPIENTS configured — skipping email')
        return False

    subject = (
        f'[FIM ALERT] {event.severity.upper()} — '
        f'{event.event_type.capitalize()} detected on {event.file_path}'
    )

    body = render_to_string('monitor/email_alert.html', {
        'event': event,
        'confidence_pct': round((event.confidence or 0) * 100, 1),
        'timestamp': event.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC'),
        'features': event.classification_features,
    })

    try:
        send_mail(
            subject=subject,
            message=_plain_text_body(event),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=recipients,
            html_message=body,
            fail_silently=False,
        )
        logger.info('Alert email sent for event %s to %s', event.id, recipients)
        return True
    except Exception as exc:
        logger.error('Failed to send alert email: %s', exc)
        return False


def _plain_text_body(event) -> str:
    return (
        f'FIM ALERT — {event.severity.upper()}\n'
        f'Event   : {event.event_type}\n'
        f'File    : {event.file_path}\n'
        f'Time    : {event.timestamp}\n'
        f'Confidence: {round((event.confidence or 0) * 100, 1)}%\n'
        f'SHA-256 : {event.sha256_hash or "N/A"}\n'
        f'Entropy : {event.entropy}\n'
    )
