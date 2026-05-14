"""
Connect watchdog signals → Celery tasks.
Imported once in AppConfig.ready().
"""
from monitor.watchers.file_watcher import (
    file_created, file_modified, file_deleted, file_moved,
)


def _dispatch(event_type, src_path, dest_path=''):
    from monitor.tasks import process_file_event
    process_file_event.delay(event_type, src_path, dest_path)


def on_created(sender, src_path, **kwargs):
    _dispatch('created', src_path)


def on_modified(sender, src_path, **kwargs):
    _dispatch('modified', src_path)


def on_deleted(sender, src_path, **kwargs):
    _dispatch('deleted', src_path)


def on_moved(sender, src_path, dest_path='', **kwargs):
    _dispatch('moved', src_path, dest_path)


def connect_signals():
    file_created.connect(on_created)
    file_modified.connect(on_modified)
    file_deleted.connect(on_deleted)
    file_moved.connect(on_moved)
