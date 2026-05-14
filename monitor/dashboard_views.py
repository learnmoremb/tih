import os
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render, redirect
from django.db.models import Count, Q
from django.utils import timezone
from datetime import timedelta
from .models import FileEvent, Alert, ScanReport, WatchedPath


@login_required
def dashboard(request):
    recent_events = FileEvent.objects.order_by('-timestamp')[:20]
    open_alerts = Alert.objects.filter(status='open').count()
    total_events = FileEvent.objects.count()
    malicious_count = FileEvent.objects.filter(is_malicious=True).count()
    severity_counts = dict(
        FileEvent.objects.values_list('severity')
        .annotate(n=Count('id'))
        .values_list('severity', 'n')
    )
    last_scan = ScanReport.objects.order_by('-started_at').first()

    # Last 5 file changes for "what changed" card — add filename + dir split
    last_changed_qs = FileEvent.objects.order_by('-timestamp')[:5]
    last_changed = []
    for e in last_changed_qs:
        last_changed.append({
            'file_path': e.file_path,
            'filename': os.path.basename(e.file_path),
            'dir_path': os.path.dirname(e.file_path),
            'event_type': e.event_type,
            'severity': e.severity,
            'timestamp': e.timestamp,
            'is_malicious': e.is_malicious,
        })

    return render(request, 'monitor/dashboard.html', {
        'recent_events': recent_events,
        'open_alerts': open_alerts,
        'total_events': total_events,
        'malicious_count': malicious_count,
        'severity_counts': severity_counts,
        'last_scan': last_scan,
        'last_changed': last_changed,
    })


@login_required
def alerts_list(request):
    alerts = Alert.objects.select_related('event').filter(status='open').order_by('-created_at')
    return render(request, 'monitor/alerts.html', {'alerts': alerts})


@login_required
def events_list(request):
    qs = FileEvent.objects.order_by('-timestamp')

    # Search by filename/path
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(file_path__icontains=q)

    # Filter by event type
    event_type = request.GET.get('type', '')
    if event_type in ('created', 'modified', 'deleted', 'moved'):
        qs = qs.filter(event_type=event_type)

    # Filter by time range
    time_range = request.GET.get('range', '')
    now = timezone.now()
    if time_range == '1h':
        qs = qs.filter(timestamp__gte=now - timedelta(hours=1))
    elif time_range == '24h':
        qs = qs.filter(timestamp__gte=now - timedelta(hours=24))
    elif time_range == '7d':
        qs = qs.filter(timestamp__gte=now - timedelta(days=7))

    # Filter malicious only
    if request.GET.get('malicious') == '1':
        qs = qs.filter(is_malicious=True)

    events = qs[:500]

    # Annotate each event with just the filename for display
    for e in events:
        e.filename = os.path.basename(e.file_path)
        e.dir_path = os.path.dirname(e.file_path)

    return render(request, 'monitor/events.html', {
        'events': events,
        'q': q,
        'active_type': event_type,
        'active_range': time_range,
        'malicious_only': request.GET.get('malicious') == '1',
        'total_count': qs.count(),
    })


@staff_member_required
def clear_events(request):
    if request.method == 'POST':
        from monitor.tasks import bulk_delete_events
        keep_path = request.POST.get('keep_path', '').strip()
        bulk_delete_events.delay(keep_path)
        return redirect('/events/?clearing=1')
    return render(request, 'monitor/clear_events.html', {
        'watched_paths': WatchedPath.objects.filter(active=True),
        'total_events': FileEvent.objects.count(),
    })


@staff_member_required
def watched_paths(request):
    error = None

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add':
            path = request.POST.get('path', '').strip()
            recursive = request.POST.get('recursive') == '1'
            if not path:
                error = 'Path cannot be empty.'
            elif not os.path.isdir(path):
                error = f'Directory does not exist: {path}'
            else:
                wp, created = WatchedPath.objects.get_or_create(
                    path=path,
                    defaults={'recursive': recursive, 'active': True},
                )
                if not created:
                    wp.active = True
                    wp.recursive = recursive
                    wp.save(update_fields=['active', 'recursive'])
                _reload_watcher()
                return redirect('/paths/')

        elif action == 'remove':
            path_id = request.POST.get('path_id')
            WatchedPath.objects.filter(pk=path_id).update(active=False)
            _reload_watcher()
            return redirect('/paths/')

    all_paths = WatchedPath.objects.order_by('-active', 'path')

    # Annotate each path with its event count
    for wp in all_paths:
        wp.event_count = FileEvent.objects.filter(
            file_path__startswith=wp.path
        ).count()

    return render(request, 'monitor/watched_paths.html', {
        'watched_paths': all_paths,
        'error': error,
    })


def _reload_watcher():
    from monitor.watchers.file_watcher import get_watcher
    watcher = get_watcher()
    watcher.stop()
    paths = list(WatchedPath.objects.filter(active=True).values_list('path', flat=True))
    if paths:
        import sys
        use_polling = sys.platform not in ('win32', 'darwin', 'linux')
        watcher.start(paths, use_polling=use_polling)
