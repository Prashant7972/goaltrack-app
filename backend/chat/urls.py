from django.urls import include, path
from rest_framework.routers import SimpleRouter
from .views import ChatGroupViewSet, MessageViewSet

app_name = "chat"

router = SimpleRouter()
router.register("chat-groups", ChatGroupViewSet, basename="chat-group")
router.register("messages", MessageViewSet, basename="message")

urlpatterns = [path("", include(router.urls))]
