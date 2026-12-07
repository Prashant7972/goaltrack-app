from django.urls import re_path
from .consumers import OrgChatConsumer

websocket_urlpatterns = [
    re_path(r"^ws/chat/(?P<org_id>\d+)/$", OrgChatConsumer.as_asgi()),
]
