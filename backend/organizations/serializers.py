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
        extra_kwargs = {"description": {"max_length": 5000}}

    def _current_membership(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        user_id = request.user.id
        for m in obj.memberships.all():
            if m.user_id == user_id:
                return m
        return None

    def get_created_by(self, obj):
        return obj.created_by_id if self._current_membership(obj) else None

    def get_owner_name(self, obj):
        return obj.created_by.full_name if obj.created_by else "Former Owner"

    def get_invite_code(self, obj):
        return obj.invite_code if self._current_membership(obj) else None

    def get_role(self, obj):
        membership = self._current_membership(obj)
        return membership.role if membership else None

    def get_member_count(self, obj):
        return len(obj.memberships.all())  # nosemgrep: python.sqlalchemy.performance.performance-improvements.len-all-count

    def get_membership_status(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return "none"
        if self._current_membership(obj):
            return "member"
        user_id = request.user.id
        if any(r.user_id == user_id and r.status == JoinRequest.STATUS_PENDING for r in obj.join_requests.all()):
            return "pending"
        return "none"

    def get_pending_requests_count(self, obj):
        membership = self._current_membership(obj)
        if not membership or membership.role != Membership.ROLE_ADMIN:
            return 0
        return sum(1 for r in obj.join_requests.all() if r.status == JoinRequest.STATUS_PENDING)


class JoinOrganizationSerializer(serializers.Serializer):
    invite_code = serializers.CharField(max_length=24)
