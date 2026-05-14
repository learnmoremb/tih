from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    FileEventViewSet, AlertViewSet, WatchedPathViewSet,
    ScanReportViewSet, FileBaselineViewSet, ClassifierView,
)

router = DefaultRouter()
router.register('events', FileEventViewSet, basename='event')
router.register('alerts', AlertViewSet, basename='alert')
router.register('watched-paths', WatchedPathViewSet, basename='watchedpath')
router.register('scan-reports', ScanReportViewSet, basename='scanreport')
router.register('baselines', FileBaselineViewSet, basename='baseline')
router.register('classifier', ClassifierView, basename='classifier')

urlpatterns = [
    path('', include(router.urls)),
]
