from django.contrib import admin
from django.utils import timezone
from .models import FileEvent, Alert, WatchedPath, FileBaseline, ScanReport


@admin.register(FileEvent)
class FileEventAdmin(admin.ModelAdmin):
    list_display = ['timestamp', 'event_type', 'file_path', 'severity', 'is_malicious', 'confidence', 'triaged']
    list_filter = ['event_type', 'severity', 'is_malicious', 'triaged']
    search_fields = ['file_path', 'sha256_hash']
    readonly_fields = ['classification_features', 'confidence', 'is_malicious', 'entropy']
    actions = ['mark_triaged', 'mark_false_positive']

    def mark_triaged(self, request, queryset):
        queryset.update(triaged=True, triaged_at=timezone.now(), triage_notes='Bulk triaged via admin')

    def mark_false_positive(self, request, queryset):
        queryset.update(is_malicious=False)

    mark_triaged.short_description = 'Mark selected events as triaged'
    mark_false_positive.short_description = 'Mark selected events as false positive'


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ['id', 'event', 'status', 'email_sent', 'created_at']
    list_filter = ['status', 'email_sent']
    search_fields = ['event__file_path']


@admin.register(WatchedPath)
class WatchedPathAdmin(admin.ModelAdmin):
    list_display = ['path', 'recursive', 'active', 'created_at']
    list_filter = ['active', 'recursive']


@admin.register(FileBaseline)
class FileBaselineAdmin(admin.ModelAdmin):
    list_display = ['file_path', 'sha256_hash', 'file_size', 'entropy', 'recorded_at']
    search_fields = ['file_path']


@admin.register(ScanReport)
class ScanReportAdmin(admin.ModelAdmin):
    list_display = ['started_at', 'completed_at', 'files_scanned', 'anomalies_found']
    readonly_fields = ['summary', 'paths_covered']
