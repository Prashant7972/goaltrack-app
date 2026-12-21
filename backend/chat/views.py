from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import IntegrityError
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from organizations.mixins import OrgScopedViewSet, parse_positive_int
from organizations.models import Membership
from .models import ChatGroup, Message
from .serializers import ChatGroupSerializer, MessageSerializer


class MessagePagination(PageNumberPagination):
    page_size = 100
    page_size_query_param = "page_size"
    max_page_size = 200


class ChatGroupViewSet(OrgScopedViewSet):
    queryset = ChatGroup.objects.all()
    serializer_class = ChatGroupSerializer
    creator_field = "created_by"

    def _require_group_manager(self, instance):
        membership = self._verify_org_membership(instance.organization, require_write=True)
        if instance.created_by_id != self.request.user.id and membership.role != Membership.ROLE_ADMIN:
            raise PermissionDenied("Only the group creator or an admin can manage this group.")

    def perform_create(self, serializer):
        try:
            super().perform_create(serializer)
        except IntegrityError:
            raise ValidationError({"name": "A chat group with this name already exists."})

    def perform_update(self, serializer):
        self._require_group_manager(serializer.instance)
        try:
            super().perform_update(serializer)
        except IntegrityError:
            raise ValidationError({"name": "A chat group with this name already exists."})

    def perform_destroy(self, instance):
        self._require_group_manager(instance)
        instance.delete()


class MessageViewSet(OrgScopedViewSet):
    queryset = Message.objects.select_related("sender").all()
    serializer_class = MessageSerializer
    pagination_class = MessagePagination
    creator_field = "sender"
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        group_id = self.request.query_params.get("group")
        if group_id == "general":
            qs = qs.filter(group__isnull=True)
        elif group_id:
            qs = qs.filter(group_id=parse_positive_int(group_id, "group"))
        return qs

    def perform_create(self, serializer):
        self._verify_org_membership(serializer.validated_data["organization"], require_write=True)
        msg = serializer.save(sender=self.request.user)
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                f"org_{msg.organization_id}_group_{msg.group_id or 'general'}",
                {
                    "type": "chat_message",
                    "message": {
                        "id": msg.id,
                        "organization": msg.organization_id,
                        "group": msg.group_id,
                        "sender": msg.sender_id,
                        "sender_name": self.request.user.full_name,
                        "sender_email": self.request.user.email,
                        "content": msg.content,
                        "created_at": msg.created_at.isoformat(),
                    },
                },
            )

    def perform_destroy(self, instance):
        membership = self._verify_org_membership(instance.organization, require_write=True)
        if instance.sender_id != self.request.user.id and membership.role != Membership.ROLE_ADMIN:
            raise PermissionDenied("You can only delete your own messages.")
        org_id, group_id, msg_id = instance.organization_id, instance.group_id, instance.id
        instance.delete()
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                f"org_{org_id}_group_{group_id or 'general'}",
                {"type": "chat_message_deleted", "deleted_id": msg_id},
            )
