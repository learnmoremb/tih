import logging
from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, IsAdminUser

from .models import FileEvent, Alert, WatchedPath, ScanReport, FileBaseline
from .serializers import (
    FileEventSerializer, AlertSerializer, WatchedPathSerializer,
    ScanReportSerializer, FileBaselineSerializer, LabelEventSerializer,
)

logger = logging.getLogger('monitor')


class FileEventViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = FileEvent.objects.all()
    serializer_class = FileEventSerializer
    filterset_fields = ['event_type', 'severity', 'is_malicious', 'triaged']

    def get_queryset(self):
        qs = super().get_queryset()
        since = self.request.query_params.get('since')
        if since:
            qs = qs.filter(timestamp__gte=since)
        return qs

    @action(detail=False, methods=['get'])
    def stats(self, request):
        from django.db.models import Count
        qs = FileEvent.objects.all()
        data = {
            'total': qs.count(),
            'malicious': qs.filter(is_malicious=True).count(),
            'by_severity': dict(
                qs.values_list('severity').annotate(n=Count('id')).values_list('severity', 'n')
            ),
            'untriaged': qs.filter(triaged=False, is_malicious=False).count(),
        }
        return Response(data)

    @action(detail=True, methods=['post'], permission_classes=[IsAdminUser])
    def label(self, request, pk=None):
        """Submit ground-truth label to improve the RF model."""
        ser = LabelEventSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        event = self.get_object()
        event.is_malicious = ser.validated_data['is_malicious']
        event.save(update_fields=['is_malicious'])
        return Response({'status': 'labelled'})


class AlertViewSet(viewsets.ModelViewSet):
    queryset = Alert.objects.select_related('event').all()
    serializer_class = AlertSerializer
    filterset_fields = ['status']

    @action(detail=True, methods=['post'])
    def acknowledge(self, request, pk=None):
        alert = self.get_object()
        alert.status = 'acknowledged'
        alert.save(update_fields=['status'])
        return Response({'status': 'acknowledged'})

    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        alert = self.get_object()
        alert.status = 'resolved'
        alert.resolved_at = timezone.now()
        alert.save(update_fields=['status', 'resolved_at'])
        return Response({'status': 'resolved'})

    @action(detail=True, methods=['post'])
    def false_positive(self, request, pk=None):
        alert = self.get_object()
        alert.status = 'false_positive'
        alert.event.is_malicious = False
        alert.event.save(update_fields=['is_malicious'])
        alert.save(update_fields=['status'])
        return Response({'status': 'false_positive'})


class WatchedPathViewSet(viewsets.ModelViewSet):
    queryset = WatchedPath.objects.all()
    serializer_class = WatchedPathSerializer
    permission_classes = [IsAdminUser]

    def perform_create(self, serializer):
        instance = serializer.save()
        self._restart_watcher()

    def perform_destroy(self, instance):
        instance.delete()
        self._restart_watcher()

    def _restart_watcher(self):
        from monitor.watchers.file_watcher import get_watcher
        watcher = get_watcher()
        watcher.stop()
        paths = list(WatchedPath.objects.filter(active=True).values_list('path', flat=True))
        watcher.start(paths)


class ScanReportViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ScanReport.objects.all()
    serializer_class = ScanReportSerializer

    @action(detail=False, methods=['post'], permission_classes=[IsAdminUser])
    def trigger(self, request):
        from monitor.tasks import scheduled_integrity_scan
        scheduled_integrity_scan.delay()
        return Response({'status': 'scan queued'}, status=status.HTTP_202_ACCEPTED)


class FileBaselineViewSet(viewsets.ModelViewSet):
    queryset = FileBaseline.objects.all()
    serializer_class = FileBaselineSerializer
    permission_classes = [IsAdminUser]


class ClassifierView(viewsets.ViewSet):
    permission_classes = [IsAdminUser]

    @action(detail=False, methods=['post'])
    def retrain(self, request):
        from monitor.tasks import retrain_classifier
        retrain_classifier.delay()
        return Response({'status': 'retraining queued'}, status=status.HTTP_202_ACCEPTED)

    @action(detail=False, methods=['get'])
    def feature_importances(self, request):
        from monitor.ml import get_classifier
        return Response(get_classifier().feature_importances())
