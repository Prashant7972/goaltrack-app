from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import CalendarEventViewSet, ChatGroupViewSet, GoalViewSet, MessageViewSet, TaskViewSet, TimeLogViewSet, WorkspaceAnalyticsView

router = DefaultRouter()
router.register("goals", GoalViewSet, basename="goal")
router.register("tasks", TaskViewSet, basename="task")
router.register("chat-groups", ChatGroupViewSet, basename="chat-group")
router.register("messages", MessageViewSet, basename="message")
router.register("events", CalendarEventViewSet, basename="event")
router.register("timelogs", TimeLogViewSet, basename="timelog")

urlpatterns = [
    path("", include(router.urls)),
    path("analytics/", WorkspaceAnalyticsView.as_view(), name="workspace-analytics"),
]
