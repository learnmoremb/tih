import logging
from django.apps import AppConfig

logger = logging.getLogger('monitor')


def _enable_wal(sender, connection, **kwargs):
    if connection.vendor == 'sqlite':
        connection.cursor().execute('PRAGMA journal_mode=WAL;')
        connection.cursor().execute('PRAGMA synchronous=NORMAL;')


class MonitorConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'monitor'

    def ready(self):
        from django.db.backends.signals import connection_created
        connection_created.connect(_enable_wal)

        from monitor.signals import connect_signals
        connect_signals()

        # Only start the watcher when explicitly requested by the server process.
        # Management commands, inline scripts, and Celery workers must NOT start it.
        import os
        if os.environ.get('FIM_START_WATCHER') == '1':
            self._start_watcher()

    def _start_watcher(self):
        try:
            import sys
            from django.conf import settings
            from monitor.models import WatchedPath
            from monitor.watchers.file_watcher import get_watcher

            paths = list(WatchedPath.objects.filter(active=True).values_list('path', flat=True))
            if not paths:
                paths = [p for p in settings.FIM_WATCHED_PATHS if p]

            # Windows  → ReadDirectoryChangesW (watchdog default Observer)
            # macOS    → FSEvents (watchdog default Observer)
            # Linux    → inotify (watchdog default Observer)
            # Anything else → polling fallback
            use_polling = sys.platform not in ('win32', 'darwin', 'linux')
            get_watcher().start(paths, use_polling=use_polling)
        except Exception as exc:
            logger.error('Failed to start file watcher: %s', exc)
