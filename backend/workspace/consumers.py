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
    async def _authenticate(self):
        self.org_id = int(self.scope["url_route"]["kwargs"]["org_id"])
        query = parse_qs(self.scope["query_string"].decode())
        token = (query.get("token") or [None])[0]
        if not token:
            await self.close(code=4001)
            return None, None, query

        user = await self._get_user_from_token(token)
        if not user:
            await self.close(code=4001)
            return None, None, query

        membership = await self._get_membership(user.id, self.org_id)
        if not membership:
            await self.close(code=4003)
            return None, None, query

        return user, membership, query

    async def disconnect(self, close_code):
        if hasattr(self, "room_group_name"):
            await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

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
    async def connect(self):
        user, membership, query = await self._authenticate()
        if not user:
            return

        group_param = (query.get("group") or ["general"])[0]
        if group_param == "general":
            self.group_id = None
        elif str(group_param).isdigit():
            self.group_id = int(group_param)
        else:
            await self.close(code=4004)
            return

        if self.group_id is not None and not await self._group_belongs_to_org(self.group_id, self.org_id):
            await self.close(code=4004)
            return

        self.user = user
        self.role = membership.role
        self.room_group_name = f"org_{self.org_id}_group_{self.group_id or 'general'}"
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

    async def receive(self, text_data):
        if self.role == Membership.ROLE_VIEWER:
            await self.send(text_data=json.dumps({"error": "Viewers have read-only access."}))
            return

        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            await self.send(text_data=json.dumps({"error": "Invalid JSON payload."}))
            return

        content = (data.get("content") or "").strip()
        if not content:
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
    async def connect(self):
        user, _, _ = await self._authenticate()
        if not user:
            return
        self.room_group_name = f"org_{self.org_id}_board"
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

    async def board_updated(self, event):
        await self.send(text_data=json.dumps({"event": "board_updated", "task_id": event.get("task_id")}))
