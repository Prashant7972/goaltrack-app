from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.core.cache import cache
from django.test import TransactionTestCase
from rest_framework import status
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User
from chat.models import ChatGroup, Message
from config.asgi import application
from organizations.models import Membership, Organization


class ChatGroupAndMessageTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="cadmin@example.com", password="Password123!", full_name="Admin", is_verified=True
        )
        self.creator = User.objects.create_user(
            email="ccreator@example.com", password="Password123!", full_name="Creator", is_verified=True
        )
        self.other = User.objects.create_user(
            email="cother@example.com", password="Password123!", full_name="Other", is_verified=True
        )
        self.org = Organization.objects.create(name="Chat Org", created_by=self.admin)
        self.other_org = Organization.objects.create(name="Other Chat Org", created_by=self.admin)
        Membership.objects.create(user=self.admin, organization=self.org, role=Membership.ROLE_ADMIN)
        Membership.objects.create(user=self.creator, organization=self.org, role=Membership.ROLE_MEMBER)
        Membership.objects.create(user=self.other, organization=self.org, role=Membership.ROLE_MEMBER)
        self.other_group = ChatGroup.objects.create(organization=self.other_org, name="Foreign", created_by=self.admin)

    def test_chat_group_duplicate_and_creator_or_admin_permissions(self):
        self.client.force_authenticate(user=self.creator)
        created = self.client.post(
            "/api/v1/workspace/chat-groups/",
            {"organization": self.org.id, "name": "Engineering"},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        group_id = created.data["id"]

        dup = self.client.post(
            "/api/v1/workspace/chat-groups/",
            {"organization": self.org.id, "name": "engineering"},
            format="json",
        )
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)

        # Other regular member cannot rename or delete someone else's group
        self.client.force_authenticate(user=self.other)
        self.assertEqual(
            self.client.patch(
                f"/api/v1/workspace/chat-groups/{group_id}/",
                {"name": "Renamed"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/workspace/chat-groups/{group_id}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Creator can delete own group
        self.client.force_authenticate(user=self.creator)
        self.assertEqual(
            self.client.delete(f"/api/v1/workspace/chat-groups/{group_id}/").status_code,
            status.HTTP_204_NO_CONTENT,
        )

    def test_rest_message_rejects_cross_org_group_and_max_length(self):
        self.client.force_authenticate(user=self.creator)
        cross_org = self.client.post(
            "/api/v1/workspace/messages/",
            {"organization": self.org.id, "group": self.other_group.id, "content": "Hi"},
            format="json",
        )
        self.assertEqual(cross_org.status_code, status.HTTP_400_BAD_REQUEST)

        too_long = self.client.post(
            "/api/v1/workspace/messages/",
            {"organization": self.org.id, "content": "x" * (Message.MAX_CONTENT_LENGTH + 1)},
            format="json",
        )
        self.assertEqual(too_long.status_code, status.HTTP_400_BAD_REQUEST)

        # Message listing is paginated
        self.client.post(
            "/api/v1/workspace/messages/",
            {"organization": self.org.id, "content": "Paginated message"},
            format="json",
        )
        listed = self.client.get(f"/api/v1/workspace/messages/?organization={self.org.id}&group=general")
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertIn("results", listed.data)
        self.assertEqual(listed.data["count"], 1)


class ChatWebSocketTests(TransactionTestCase):
    async def test_origin_first_message_auth_rest_broadcast_and_live_removal(self):
        user = await sync_to_async(User.objects.create_user)(
            email="wsuser@example.com", password="Password123!", full_name="WS User", is_verified=True
        )
        org = await sync_to_async(Organization.objects.create)(name="WS Org", created_by=user)
        membership = await sync_to_async(Membership.objects.create)(
            user=user, organization=org, role=Membership.ROLE_ADMIN
        )
        group = await sync_to_async(ChatGroup.objects.create)(organization=org, name="General", created_by=user)
        token = str(AccessToken.for_user(user))
        origin_headers = [(b"host", b"localhost"), (b"origin", b"http://localhost")]

        bad_origin_comm = WebsocketCommunicator(
            application,
            f"/ws/chat/{org.id}/?group={group.id}",
            headers=[(b"host", b"localhost"), (b"origin", b"https://evil.example.com")],
        )
        bad_connected, _ = await bad_origin_comm.connect()
        self.assertFalse(bad_connected)

        chat_comm = WebsocketCommunicator(
            application,
            f"/ws/chat/{org.id}/?group={group.id}",
            headers=origin_headers,
        )
        connected, _ = await chat_comm.connect()
        self.assertTrue(connected)
        await chat_comm.send_json_to({"type": "auth", "token": token})
        self.assertEqual((await chat_comm.receive_json_from())["type"], "auth_ok")

        await chat_comm.send_json_to({"content": "Hello Secure WS"})
        self.assertEqual((await chat_comm.receive_json_from())["content"], "Hello Secure WS")

        # REST POST message broadcasts to live WebSocket client
        def _post_rest_msg():
            client = APIClient()
            client.force_authenticate(user=user)
            return client.post(
                "/api/v1/workspace/messages/",
                {"organization": org.id, "group": group.id, "content": "From REST"},
                format="json",
            )

        rest_resp = await sync_to_async(_post_rest_msg)()
        self.assertEqual(rest_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual((await chat_comm.receive_json_from())["content"], "From REST")

        await chat_comm.send_json_to({"content": "x" * (Message.MAX_CONTENT_LENGTH + 1)})
        self.assertIn("error", await chat_comm.receive_json_from())

        # Non-dict JSON returns an error instead of crashing the consumer
        await chat_comm.send_json_to(["not", "an", "object"])
        self.assertIn("error", await chat_comm.receive_json_from())

        await sync_to_async(membership.delete)()
        await chat_comm.send_json_to({"content": "Still there?"})
        close_msg = await chat_comm.receive_output()
        self.assertEqual(close_msg["type"], "websocket.close")
        await chat_comm.disconnect()

    async def test_board_consumer_disconnects_on_removed_membership(self):
        from channels.layers import get_channel_layer

        user = await sync_to_async(User.objects.create_user)(
            email="wsboard@example.com", password="Password123!", full_name="WS Board", is_verified=True
        )
        org = await sync_to_async(Organization.objects.create)(name="WS Board Org", created_by=user)
        membership = await sync_to_async(Membership.objects.create)(
            user=user, organization=org, role=Membership.ROLE_MEMBER
        )
        token = str(AccessToken.for_user(user))
        comm = WebsocketCommunicator(
            application,
            f"/ws/board/{org.id}/",
            headers=[(b"host", b"localhost"), (b"origin", b"http://localhost")],
        )
        connected, _ = await comm.connect()
        self.assertTrue(connected)
        await comm.send_json_to({"type": "auth", "token": token})
        self.assertEqual((await comm.receive_json_from())["type"], "auth_ok")

        await sync_to_async(membership.delete)()
        channel_layer = get_channel_layer()
        await channel_layer.group_send(f"org_{org.id}_board_public", {"type": "board_updated"})
        close_msg = await comm.receive_output()
        self.assertEqual(close_msg["type"], "websocket.close")
        self.assertEqual(close_msg["code"], 4003)
        await comm.disconnect()
