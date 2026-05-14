from rest_framework import serializers
from .models import FileEvent, Alert, WatchedPath, ScanReport, FileBaseline


class FileEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = FileEvent
        fields = '__all__'
        read_only_fields = [
            'is_malicious', 'confidence', 'severity',
            'classification_features', 'triaged', 'triaged_at',
        ]


class AlertSerializer(serializers.ModelSerializer):
    event = FileEventSerializer(read_only=True)

    class Meta:
        model = Alert
        fields = '__all__'


class WatchedPathSerializer(serializers.ModelSerializer):
    class Meta:
        model = WatchedPath
        fields = '__all__'


class ScanReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScanReport
        fields = '__all__'


class FileBaselineSerializer(serializers.ModelSerializer):
    class Meta:
        model = FileBaseline
        fields = '__all__'


class LabelEventSerializer(serializers.Serializer):
    """Used to submit ground-truth labels for retraining."""
    event_id = serializers.IntegerField()
    is_malicious = serializers.BooleanField()
