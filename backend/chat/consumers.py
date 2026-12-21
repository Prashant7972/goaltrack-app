import asyncio
import json
import time
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework_simplejwt.tokens import AccessToken

from organizations.models import Membership
from .models import ChatGroup, Message

User = get_user_model()


def _atomic_counter_acquire(key, limit, timeout):
    if cache.add(key, 1, timeout=timeout):
        return True
    try:
        new_val = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=timeout)
        return True
    if new_val > limit:
        try:
            cache.decr(key)
        except ValueError:
            pass
        return False
    return True


def _atomic_counter_release(key):
    try:
        new_val = cache.decr(key)
        if new_val < 0:
            cache.set(key, 0, timeout=15)
    except ValueError:
        pass


class OrgWsMixin:
    AUTH_TIMEOUT_SECONDS = 5
    MAX_UNAUTH_PER_IP = 20

    def _client_ip(self):
        num_proxies = settings.REST_FRAMEWORK.get("NUM_PROXIES", 0)
        if num_proxies > 0:
            for k, v in self.scope.get("headers") or []:
                if k == b"x-forwarded-for":
                    parts = [p.strip() for p in v.decode("latin1").split(",") if p.strip()]
                    if len(parts) >= num_proxies:
                        return parts[-num_proxies]
                    break
        client = self.scope.get("client")
        return client[0] if client else "unknown"

    def _acquire_unauth_slot(self):
        key = f"ws_unauth:{self._client_ip()}"
        if not _atomic_counter_acquire(key, self.MAX_UNAUTH_PER_IP, self.AUTH_TIMEOUT_SECONDS + 10):
            return False
        self._holds_unauth_slot = True
        return True

    def _release_unauth_slot(self):
        if getattr(self, "_holds_unauth_slot", False):
            _atomic_counter_release(f"ws_unauth:{self._client_ip()}")
            self._holds_unauth_slot = False

    async def _prepare_connect(self):
        return True

    async def _on_authenticated(self, user, membership):
        return True

    async def _joined_groups(self):
        return [self.room_group_name] if self.room_group_name else []

    async def connect(self):
        self.org_id = int(self.scope["url_route"]["kwargs"]["org_id"])
        self.authenticated = False
        self.user = None
        self.role = None
        self._token_exp = None
        self.room_group_name = None
        self.extra_groups = []
        self._auth_timeout_task = None
        self._holds_unauth_slot = False

        if not self._acquire_unauth_slot():
            await self.close(code=4029)
            return

        if not await self._prepare_connect():
            self._release_unauth_slot()
            return

        await self.accept()
        self._auth_timeout_task = asyncio.create_task(self._enforce_auth_timeout())

    async def _enforce_auth_timeout(self):
        try:
            await asyncio.sleep(self.AUTH_TIMEOUT_SECONDS)
            if not self.authenticated:
                await self.close(code=4001)
        except asyncio.CancelledError:
            return

    def _cancel_auth_timeout(self):
        if self._auth_timeout_task and not self._auth_timeout_task.done():
            self._auth_timeout_task.cancel()
            self._auth_timeout_task = None

    async def disconnect(self, close_code):
        self._cancel_auth_timeout()
        self._release_unauth_slot()
        for group_name in await self._joined_groups():
            await self.channel_layer.group_discard(group_name, self.channel_name)

    async def _handle_auth(self, data):
        if not isinstance(data, dict):
            await self.close(code=4001)
            return False
        token = data.get("token") if data.get("type") == "auth" else None
        if not isinstance(token, str) or not token:
            await self.close(code=4001)
            return False

        user, token_exp = await self._get_user_from_token(token)
        if not user:
            await self.close(code=4001)
            return False

        membership = await self._get_membership(user.id, self.org_id)
        if not membership:
            await self.close(code=4003)
            return False

        if not await self._on_authenticated(user, membership):
            return False

        self.user = user
        self.role = membership.role
        self._token_exp = token_exp
        self.authenticated = True
        self._cancel_auth_timeout()
        self._release_unauth_slot()
        for group_name in await self._joined_groups():
            await self.channel_layer.group_add(group_name, self.channel_name)
        await self.send(text_data=json.dumps({"type": "auth_ok"}))
        return True

    @database_sync_to_async
    def _get_user_from_token(self, token):
        try:
            validated = AccessToken(token)
            user = User.objects.get(id=validated["user_id"], is_active=True, is_verified=True)
            return user, int(validated["exp"])
        except Exception:
            return None, None

    @database_sync_to_async
    def _get_membership(self, user_id, org_id):
        return (
            Membership.objects.select_related("user")
            .filter(user_id=user_id, organization_id=org_id, user__is_active=True, user__is_verified=True)
            .first()
        )


class OrgChatConsumer(OrgWsMixin, AsyncWebsocketConsumer):
    MAX_MESSAGES_PER_WINDOW = 20
    RATE_WINDOW_SECONDS = 10

    def _allow_message(self):
        return _atomic_counter_acquire(
            f"ws_msg_rate:{self.user.id}", self.MAX_MESSAGES_PER_WINDOW, self.RATE_WINDOW_SECONDS
        )

    async def _prepare_connect(self):
        query = parse_qs(self.scope["query_string"].decode())
        group_param = (query.get("group") or ["general"])[0]
        if group_param == "general":
            self.group_id = None
        elif str(group_param).isdigit():
            self.group_id = int(group_param)
        else:
            await self.close(code=4004)
            return False
        return True

    async def _on_authenticated(self, user, membership):
        if self.group_id is not None and not await self._group_belongs_to_org(self.group_id, self.org_id):
            await self.close(code=4004)
            return False
        self.room_group_name = f"org_{self.org_id}_group_{self.group_id or 'general'}"
        return True

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            await self.send(text_data=json.dumps({"error": "Invalid JSON payload."}))
            return

        if not isinstance(data, dict):
            await self.send(text_data=json.dumps({"error": "JSON object expected."}))
            return

        if not self.authenticated:
            await self._handle_auth(data)
            return

        if self._token_exp is None or time.time() >= self._token_exp:
            await self.close(code=4001)
            return

        membership = await self._get_membership(self.user.id, self.org_id)
        if not membership:
            await self.close(code=4003)
            return
        if membership.role == Membership.ROLE_VIEWER:
            await self.send(text_data=json.dumps({"error": "Viewers have read-only access."}))
            return
        if not self._allow_message():
            await self.send(text_data=json.dumps({"error": "Rate limit exceeded. Slow down."}))
            return

        raw_content = data.get("content")
        if not isinstance(raw_content, str):
            return
        content = raw_content.strip()
        if not content:
            return
        if len(content) > Message.MAX_CONTENT_LENGTH:
            await self.send(
                text_data=json.dumps({"error": f"Message cannot exceed {Message.MAX_CONTENT_LENGTH} characters."})
            )
            return

        msg = await self._create_message(self.org_id, self.group_id, self.user.id, content)
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "chat_message",
                "message": {
                    "id": msg.id,
                    "organization": msg.organization_id,
                    "group": msg.group_id,
                    "sender": msg.sender_id,
                    "sender_name": self.user.full_name,
                    "sender_email": self.user.email,
                    "content": msg.content,
                    "created_at": msg.created_at.isoformat(),
                },
            },
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps(event["message"]))

    async def chat_message_deleted(self, event):
        await self.send(text_data=json.dumps({"deleted_id": event["deleted_id"]}))

    @database_sync_to_async
    def _group_belongs_to_org(self, group_id, org_id):
        return ChatGroup.objects.filter(id=group_id, organization_id=org_id).exists()

    @database_sync_to_async
    def _create_message(self, org_id, group_id, user_id, content):
        return Message.objects.create(
            organization_id=org_id,
            group_id=group_id,
            sender_id=user_id,
            content=content,
        )


class OrgBoardConsumer(OrgWsMixin, AsyncWebsocketConsumer):
    async def _joined_groups(self):
        groups = []
        if self.room_group_name:
            groups.append(self.room_group_name)
        groups.extend(self.extra_groups)
        return groups

    async def _on_authenticated(self, user, membership):
        self.room_group_name = f"org_{self.org_id}_user_{user.id}_board"
        self.extra_groups = [f"org_{self.org_id}_board_public"]
        return True

    async def receive(self, text_data):
        if not self.authenticated:
            try:
                data = json.loads(text_data)
            except json.JSONDecodeError:
                await self.close(code=4001)
                return
            if not isinstance(data, dict):
                await self.close(code=4001)
                return
            await self._handle_auth(data)

    async def board_updated(self, event):
        if self._token_exp is None or time.time() >= self._token_exp:
            await self.close(code=4001)
            return
        membership = await self._get_membership(self.user.id, self.org_id)
        if not membership:
            await self.close(code=4003)
            return
        await self.send(text_data=json.dumps({"event": "board_updated"}))
