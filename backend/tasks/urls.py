from django.urls import include, path
from rest_framework.routers import SimpleRouter
from .views import TaskActivityViewSet, TaskCommentViewSet, TaskViewSet

app_name = "tasks"

router = SimpleRouter()
router.register("tasks", TaskViewSet, basename="task")
router.register("task-comments", TaskCommentViewSet, basename="task-comment")
router.register("task-activities", TaskActivityViewSet, basename="task-activity")

urlpatterns = [path("", include(router.urls))]
