from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from .models import Membership


def parse_positive_int(value, field_name):
    try:
        parsed = int(value)
        if parsed <= 0:
            raise ValueError
        return parsed
    except (TypeError, ValueError):
        raise ValidationError({field_name: f"Invalid {field_name} id."})


class OrgScopedViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    creator_field = None

    def get_queryset(self):
        user_orgs = Membership.objects.filter(user=self.request.user).values_list("organization_id", flat=True)
        qs = self.queryset.filter(organization_id__in=user_orgs)
        org_id = self.request.query_params.get("organization")
        if org_id:
            qs = qs.filter(organization_id=parse_positive_int(org_id, "organization"))
        return qs

    def _verify_org_membership(self, organization, require_write=False):
        membership = Membership.objects.filter(organization=organization, user=self.request.user).first()
        if not membership:
            raise PermissionDenied("You are not a member of this organization.")
        if require_write and membership.role == Membership.ROLE_VIEWER:
            raise PermissionDenied("Viewers have read-only access in this organization.")
        return membership

    def perform_create(self, serializer):
        self._verify_org_membership(serializer.validated_data["organization"], require_write=True)
        extra = {self.creator_field: self.request.user} if self.creator_field else {}
        serializer.save(**extra)

    def perform_update(self, serializer):
        self._verify_org_membership(serializer.instance.organization, require_write=True)
        new_org = serializer.validated_data.get("organization")
        if new_org and new_org.id != serializer.instance.organization_id:
            raise PermissionDenied("Cannot move records between organizations.")
        serializer.save()

    def perform_destroy(self, instance):
        self._verify_org_membership(instance.organization, require_write=True)
        instance.delete()
