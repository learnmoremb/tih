"""WebSocket consumer + broadcast helper for real-time dashboard updates."""
import json
import logging

from channels.generic.websocket import AsyncJsonWebsocketConsumer

logger = logging.getLogger('monitor')


class AlertConsumer(AsyncJsonWebsocketConsumer):
    GROUP = 'fim_alerts'

    async def connect(self):
        if not self.scope['user'].is_authenticated:
            await self.close()
            return
        await self.channel_layer.group_add(self.GROUP, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        await self.channel_layer.group_discard(self.GROUP, self.channel_name)

    async def fim_alert(self, event):
        await self.send_json(event['payload'])


def broadcast_event(file_event) -> None:
    """
    Push a JSON summary of file_event to all connected dashboard clients.
    Safe to call from synchronous code (uses async_to_sync internally).
    """
    from asgiref.sync import async_to_sync
    from channels.layers import get_channel_layer

    channel_layer = get_channel_layer()
    if channel_layer is None:
        return

    payload = {
        'id': file_event.id,
        'event_type': file_event.event_type,
        'file_path': file_event.file_path,
        'severity': file_event.severity,
        'is_malicious': file_event.is_malicious,
        'confidence': file_event.confidence,
        'timestamp': file_event.timestamp.isoformat(),
    }
    try:
        async_to_sync(channel_layer.group_send)(
            AlertConsumer.GROUP,
            {'type': 'fim.alert', 'payload': payload},
        )
    except Exception as exc:
        logger.warning('WebSocket broadcast failed: %s', exc)
