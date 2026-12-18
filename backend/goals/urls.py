from django.urls import include, path
from rest_framework.routers import SimpleRouter
from .views import GoalViewSet, SubGoalViewSet

app_name = "goals"

router = SimpleRouter()
router.register("goals", GoalViewSet, basename="goal")
router.register("subgoals", SubGoalViewSet, basename="subgoal")

urlpatterns = [path("", include(router.urls))]
