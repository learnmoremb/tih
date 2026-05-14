"""
Cross-platform startup initializer for FIM Monitor.
Called by run_macos.sh and start_windows.bat before launching services.
"""
import json
import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'fim_monitor.settings')

import django
django.setup()

from django.conf import settings
from django.contrib.auth import get_user_model
from monitor.models import WatchedPath

# ── Superuser ──────────────────────────────────────────────────────────────────
User = get_user_model()
if not User.objects.filter(is_superuser=True).exists():
    User.objects.create_superuser('admin', 'admin@localhost', 'admin123')
    print('[FIM] Superuser created: admin / admin123')
else:
    print('[FIM] Superuser already exists.')

# ── Sync watched paths ────────────────────────────────────────────────────────
configured = {
    os.path.normpath(p.strip())
    for p in settings.FIM_WATCHED_PATHS
    if p.strip()
}

removed = WatchedPath.objects.exclude(path__in=configured).update(active=False)
if removed:
    print(f'[FIM] Deactivated {removed} old watched path(s).')

for p in configured:
    if os.path.isdir(p):
        obj, created = WatchedPath.objects.get_or_create(path=p)
        if not obj.active:
            obj.active = True
            obj.save(update_fields=['active'])
        print(f'[FIM] Watching: {p}')
    else:
        print(f'[FIM] WARNING: path not found, skipping: {p}')

# ── Periodic tasks ────────────────────────────────────────────────────────────
from django_celery_beat.models import IntervalSchedule, PeriodicTask

scan_sched, _ = IntervalSchedule.objects.get_or_create(
    every=5, period=IntervalSchedule.MINUTES)
PeriodicTask.objects.get_or_create(
    name='Integrity scan every 5 min',
    defaults={
        'interval': scan_sched,
        'task': 'monitor.tasks.scheduled_integrity_scan',
        'args': json.dumps([]),
    },
)

retrain_sched, _ = IntervalSchedule.objects.get_or_create(
    every=1, period=IntervalSchedule.HOURS)
PeriodicTask.objects.get_or_create(
    name='Retrain RF classifier hourly',
    defaults={
        'interval': retrain_sched,
        'task': 'monitor.tasks.retrain_classifier',
        'args': json.dumps([]),
    },
)

print('[FIM] Periodic tasks registered.')
