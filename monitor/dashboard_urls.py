from django.urls import path
from . import dashboard_views

urlpatterns = [
    path('', dashboard_views.dashboard, name='dashboard'),
    path('alerts/', dashboard_views.alerts_list, name='alerts'),
    path('events/', dashboard_views.events_list, name='events'),
    path('events/clear/', dashboard_views.clear_events, name='clear_events'),
    path('paths/', dashboard_views.watched_paths, name='watched_paths'),
]
