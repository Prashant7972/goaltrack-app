import os
from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
from django.urls import re_path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django_asgi_app = get_asgi_application()

from workspace.consumers import OrgBoardConsumer, OrgChatConsumer  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": URLRouter(
            [
                re_path(r"^ws/chat/(?P<org_id>\d+)/$", OrgChatConsumer.as_asgi()),
                re_path(r"^ws/board/(?P<org_id>\d+)/$", OrgBoardConsumer.as_asgi()),
            ]
        ),
    }
)
