from django.urls import include, path
from rest_framework.routers import SimpleRouter
from .views import ProjectViewSet, SprintViewSet

app_name = "projects"

router = SimpleRouter()
router.register("projects", ProjectViewSet, basename="project")
router.register("sprints", SprintViewSet, basename="sprint")

urlpatterns = [path("", include(router.urls))]
