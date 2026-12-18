from django.urls import include, path
from rest_framework.routers import SimpleRouter
from .views import CalendarEventViewSet, TimeLogViewSet, WorkspaceAnalyticsView

app_name = "tracking"

router = SimpleRouter()
router.register("events", CalendarEventViewSet, basename="event")
router.register("timelogs", TimeLogViewSet, basename="timelog")

urlpatterns = [
    path("", include(router.urls)),
    path("analytics/", WorkspaceAnalyticsView.as_view(), name="workspace-analytics"),
]
