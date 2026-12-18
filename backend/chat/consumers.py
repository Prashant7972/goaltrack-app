import asyncio
import json
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken

from organizations.models import Membership
from .models import ChatGroup, Message

User = get_user_model()


class OrgWsMixin:
    AUTH_TIMEOUT_SECONDS = 5

    async def _prepare_connect(self):
        return True

    async def _on_authenticated(self, user, membership):
        return True

    async def connect(self):
        self.org_id = int(self.scope["url_route"]["kwargs"]["org_id"])
        self.authenticated = False
        self.user = None
        self.role = None
        self.room_group_name = None
        self._auth_timeout_task = None

        if not await self._prepare_connect():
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
        if self.room_group_name:
            await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def _handle_auth(self, data):
        token = data.get("token") if data.get("type") == "auth" else None
        if not isinstance(token, str) or not token:
            await self.close(code=4001)
            return False

        user = await self._get_user_from_token(token)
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
        self.authenticated = True
        self._cancel_auth_timeout()
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.send(text_data=json.dumps({"type": "auth_ok"}))
        return True

    @database_sync_to_async
    def _get_user_from_token(self, token):
        try:
            validated = AccessToken(token)
            return User.objects.get(id=validated["user_id"], is_active=True, is_verified=True)
        except Exception:
            return None

    @database_sync_to_async
    def _get_membership(self, user_id, org_id):
        return Membership.objects.filter(user_id=user_id, organization_id=org_id).first()


class OrgChatConsumer(OrgWsMixin, AsyncWebsocketConsumer):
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

        if not self.authenticated:
            await self._handle_auth(data)
            return

        # Re-verify live membership and role in case the user was removed or demoted while connected.
        membership = await self._get_membership(self.user.id, self.org_id)
        if not membership:
            await self.close(code=4003)
            return
        if membership.role == Membership.ROLE_VIEWER:
            await self.send(text_data=json.dumps({"error": "Viewers have read-only access."}))
            return

        content = (data.get("content") or "").strip()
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
    async def _on_authenticated(self, user, membership):
        self.room_group_name = f"org_{self.org_id}_board"
        return True

    async def receive(self, text_data):
        if not self.authenticated:
            try:
                data = json.loads(text_data)
            except json.JSONDecodeError:
                await self.close(code=4001)
                return
            await self._handle_auth(data)

    async def board_updated(self, event):
        await self.send(text_data=json.dumps({"event": "board_updated", "task_id": event.get("task_id")}))
