from rest_framework import serializers
from .models import ChatGroup, Message


class ChatGroupSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = ChatGroup
        fields = "__all__"
        read_only_fields = ("id", "created_by", "created_at")

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        name = attrs.get("name") or getattr(self.instance, "name", None)
        if name is not None:
            name = name.strip()
            attrs["name"] = name
        if org and name:
            qs = ChatGroup.objects.filter(organization=org, name__iexact=name)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError({"name": "A chat group with this name already exists."})
        return attrs


class MessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source="sender.full_name", read_only=True)
    sender_email = serializers.EmailField(source="sender.email", read_only=True)

    class Meta:
        model = Message
        fields = "__all__"
        read_only_fields = ("id", "sender", "created_at")

    def validate_content(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Message content cannot be blank.")
        if len(cleaned) > Message.MAX_CONTENT_LENGTH:
            raise serializers.ValidationError(
                f"Message content cannot exceed {Message.MAX_CONTENT_LENGTH} characters."
            )
        return cleaned

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        group = attrs.get("group") if "group" in attrs else getattr(self.instance, "group", None)
        if group and org and group.organization_id != org.id:
            raise serializers.ValidationError({"group": "Chat group must belong to the same organization."})
        return attrs
