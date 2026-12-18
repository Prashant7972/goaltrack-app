import os
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator
from django.core.asgi import get_asgi_application
from django.urls import re_path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django_asgi_app = get_asgi_application()

from chat.consumers import OrgBoardConsumer, OrgChatConsumer  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AllowedHostsOriginValidator(
            URLRouter(
                [
                    re_path(r"^ws/chat/(?P<org_id>\d+)/$", OrgChatConsumer.as_asgi()),
                    re_path(r"^ws/board/(?P<org_id>\d+)/$", OrgBoardConsumer.as_asgi()),
                ]
            )
        ),
    }
)
