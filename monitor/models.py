from django.db import models
from django.utils import timezone


class WatchedPath(models.Model):
    path = models.CharField(max_length=1024, unique=True)
    recursive = models.BooleanField(default=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.path

    class Meta:
        verbose_name_plural = 'Watched Paths'


class FileBaseline(models.Model):
    """Known-good snapshot of a file used for integrity comparison."""
    file_path = models.CharField(max_length=2048, unique=True)
    sha256_hash = models.CharField(max_length=64)
    file_size = models.BigIntegerField()
    last_modified = models.DateTimeField()
    owner = models.CharField(max_length=256, blank=True)
    permissions = models.CharField(max_length=64, blank=True)
    entropy = models.FloatField(default=0.0)
    recorded_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.file_path

    class Meta:
        indexes = [models.Index(fields=['file_path'])]


class FileEvent(models.Model):
    EVENT_TYPES = [
        ('created', 'Created'),
        ('modified', 'Modified'),
        ('deleted', 'Deleted'),
        ('moved', 'Moved'),
    ]

    SEVERITY = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ]

    event_type = models.CharField(max_length=20, choices=EVENT_TYPES)
    file_path = models.CharField(max_length=2048)
    dest_path = models.CharField(max_length=2048, blank=True)  # for moves
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)

    # Metadata at time of event
    file_size = models.BigIntegerField(null=True, blank=True)
    sha256_hash = models.CharField(max_length=64, blank=True)
    owner = models.CharField(max_length=256, blank=True)
    permissions = models.CharField(max_length=64, blank=True)
    entropy = models.FloatField(null=True, blank=True)
    extension = models.CharField(max_length=32, blank=True)
    mime_type = models.CharField(max_length=128, blank=True)

    # Classification
    is_malicious = models.BooleanField(null=True, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    severity = models.CharField(max_length=10, choices=SEVERITY, default='low')
    classification_features = models.JSONField(default=dict)

    # Triage
    triaged = models.BooleanField(default=False)
    triaged_at = models.DateTimeField(null=True, blank=True)
    triage_notes = models.TextField(blank=True)

    def __str__(self):
        return f'{self.event_type} | {self.file_path} | {self.timestamp}'

    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['timestamp']),
            models.Index(fields=['is_malicious']),
            models.Index(fields=['severity']),
        ]


class Alert(models.Model):
    STATUS = [
        ('open', 'Open'),
        ('acknowledged', 'Acknowledged'),
        ('resolved', 'Resolved'),
        ('false_positive', 'False Positive'),
    ]

    event = models.OneToOneField(FileEvent, on_delete=models.CASCADE, related_name='alert')
    status = models.CharField(max_length=20, choices=STATUS, default='open')
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    email_sent = models.BooleanField(default=False)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    def __str__(self):
        return f'Alert [{self.status}] — {self.event.file_path}'

    class Meta:
        ordering = ['-created_at']


class ScanReport(models.Model):
    started_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)
    files_scanned = models.IntegerField(default=0)
    anomalies_found = models.IntegerField(default=0)
    paths_covered = models.JSONField(default=list)
    summary = models.JSONField(default=dict)

    def __str__(self):
        return f'Scan {self.started_at} — {self.files_scanned} files'

    class Meta:
        ordering = ['-started_at']
