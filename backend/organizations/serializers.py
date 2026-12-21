from rest_framework import serializers
from .models import JoinRequest, Membership, Organization


class MembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = Membership
        fields = ("id", "user", "user_email", "user_name", "role", "joined_at")
        read_only_fields = ("id", "user", "joined_at")


class JoinRequestSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = JoinRequest
        fields = ("id", "user", "user_email", "user_name", "status", "created_at", "updated_at")
        read_only_fields = ("id", "user", "status", "created_at", "updated_at")


class OrganizationSerializer(serializers.ModelSerializer):
    created_by = serializers.SerializerMethodField()
    owner_name = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()
    member_count = serializers.SerializerMethodField()
    membership_status = serializers.SerializerMethodField()
    pending_requests_count = serializers.SerializerMethodField()
    invite_code = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = (
            "id",
            "name",
            "description",
            "invite_code",
            "created_by",
            "owner_name",
            "created_at",
            "role",
            "member_count",
            "membership_status",
            "pending_requests_count",
        )
        read_only_fields = ("id", "invite_code", "created_by", "created_at")

    def get_created_by(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        if obj.memberships.filter(user=request.user).exists():
            return obj.created_by_id
        return None

    def get_owner_name(self, obj):
        return obj.created_by.full_name if obj.created_by else "Former Owner"

    def get_invite_code(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        if obj.memberships.filter(user=request.user).exists():
            return obj.invite_code
        return None

    def get_role(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        membership = obj.memberships.filter(user=request.user).first()
        return membership.role if membership else None

    def get_member_count(self, obj):
        return obj.memberships.count()

    def get_membership_status(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return "none"
        if obj.memberships.filter(user=request.user).exists():
            return "member"
        if obj.join_requests.filter(user=request.user, status=JoinRequest.STATUS_PENDING).exists():
            return "pending"
        return "none"

    def get_pending_requests_count(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return 0
        if not obj.memberships.filter(user=request.user, role=Membership.ROLE_ADMIN).exists():
            return 0
        return obj.join_requests.filter(status=JoinRequest.STATUS_PENDING).count()


class JoinOrganizationSerializer(serializers.Serializer):
    invite_code = serializers.CharField(max_length=24)
