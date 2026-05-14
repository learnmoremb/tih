"""
Real-time file system watcher using watchdog.
Emits Django signals on every file event so downstream
handlers (Celery tasks, WebSocket broadcast) stay decoupled.
"""
import logging
import os
import threading

from django.conf import settings
from django.dispatch import Signal
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer
from watchdog.observers.polling import PollingObserver

logger = logging.getLogger('monitor')

# Signals emitted for each watchdog event type
file_created = Signal()
file_modified = Signal()
file_deleted = Signal()
file_moved = Signal()

# Always exclude the project's own directory so the watcher never
# detects its own DB writes, log writes, or static file changes.
# Normalize once at import time — os.path.normcase lowercases on Windows
# so comparisons work on case-insensitive NTFS as well as macOS/Linux.
_PROJECT_DIR = os.path.normcase(os.path.normpath(str(settings.BASE_DIR)))

_IGNORED_NAMES = {
    '.DS_Store', 'Thumbs.db', 'desktop.ini',
    '.localized', '.Spotlight-V100', '.fseventsd',
}

_IGNORED_EXTENSIONS = {'.swp', '.swo', '.tmp', '.temp'}


def _should_ignore(path: str) -> bool:
    """Return True if this path should be silently skipped."""
    norm = os.path.normcase(os.path.normpath(path))
    if norm.startswith(_PROJECT_DIR):
        return True
    name = os.path.basename(path)
    if name in _IGNORED_NAMES:
        return True
    _, ext = os.path.splitext(name)
    if ext in _IGNORED_EXTENSIONS or name.endswith('~'):
        return True
    return False


class FIMEventHandler(FileSystemEventHandler):
    def on_created(self, event):
        if event.is_directory or _should_ignore(event.src_path):
            return
        logger.debug('Created: %s', event.src_path)
        file_created.send(sender=self.__class__, src_path=event.src_path)

    def on_modified(self, event):
        if event.is_directory or _should_ignore(event.src_path):
            return
        logger.debug('Modified: %s', event.src_path)
        file_modified.send(sender=self.__class__, src_path=event.src_path)

    def on_deleted(self, event):
        if event.is_directory or _should_ignore(event.src_path):
            return
        logger.debug('Deleted: %s', event.src_path)
        file_deleted.send(sender=self.__class__, src_path=event.src_path)

    def on_moved(self, event):
        if event.is_directory or _should_ignore(event.src_path):
            return
        logger.debug('Moved: %s → %s', event.src_path, event.dest_path)
        file_moved.send(
            sender=self.__class__,
            src_path=event.src_path,
            dest_path=event.dest_path,
        )


class FileWatcherService:
    """
    Singleton service that manages one Observer thread watching
    all paths configured in WatchedPath model.
    Uses native OS events on Windows (ReadDirectoryChangesW) via
    watchdog's default Observer; falls back to polling otherwise.
    """

    def __init__(self):
        self._observer: Observer | None = None
        self._lock = threading.Lock()
        self._running = False

    def start(self, paths: list[str], use_polling: bool = False):
        with self._lock:
            if self._running:
                logger.warning('Watcher already running')
                return
            ObserverClass = PollingObserver if use_polling else Observer
            self._observer = ObserverClass()
            self._observer.daemon = True  # never block process exit
            handler = FIMEventHandler()
            for path in paths:
                try:
                    self._observer.schedule(handler, path, recursive=True)
                    logger.info('Watching: %s', path)
                except (FileNotFoundError, OSError) as exc:
                    logger.error('Cannot watch %s: %s', path, exc)
            self._observer.start()
            self._running = True
            logger.info('File watcher started (%s)', ObserverClass.__name__)

    def stop(self):
        with self._lock:
            if self._observer and self._running:
                self._observer.stop()
                self._observer.join()
                self._running = False
                logger.info('File watcher stopped')

    def is_running(self) -> bool:
        return self._running


_watcher = FileWatcherService()


def get_watcher() -> FileWatcherService:
    return _watcher
