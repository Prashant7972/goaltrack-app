from django.db import IntegrityError, transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from goals.models import GoalMember
from .models import JoinRequest, Membership, Organization
from .serializers import JoinOrganizationSerializer, JoinRequestSerializer, MembershipSerializer, OrganizationSerializer


class PortalPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 50


class JoinRateThrottle(SimpleRateThrottle):
    scope = "join"

    def get_cache_key(self, request, view):
        # Throttle by IP so cooperating accounts from one host cannot pool guesses.
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class OrganizationViewSet(viewsets.ModelViewSet):
    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            Organization.objects.filter(memberships__user=self.request.user)
            .select_related("created_by")
            .prefetch_related("memberships", "join_requests")
            .distinct()
        )

    def _require_admin(self, org):
        if not Membership.objects.filter(
            organization=org, user=self.request.user, role=Membership.ROLE_ADMIN
        ).exists():
            raise PermissionDenied("Only organization admins can perform this action.")

    def perform_create(self, serializer):
        with transaction.atomic():
            org = serializer.save(created_by=self.request.user)
            Membership.objects.create(organization=org, user=self.request.user, role=Membership.ROLE_ADMIN)

    def perform_update(self, serializer):
        self._require_admin(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._require_admin(instance)
        instance.delete()

    @action(detail=False, methods=["get"])
    def portal(self, request):
        orgs = (
            Organization.objects.select_related("created_by")
            .prefetch_related("memberships", "join_requests")
            .order_by("-created_at")
        )
        search = (request.query_params.get("search") or "").strip()
        if search:
            orgs = orgs.filter(name__icontains=search)
        paginator = PortalPagination()
        page = paginator.paginate_queryset(orgs, request, view=self)
        serializer = OrganizationSerializer(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)

    @action(detail=True, methods=["post"])
    def apply(self, request, pk=None):
        with transaction.atomic():
            try:
                org = Organization.objects.select_for_update().get(pk=pk)
            except Organization.DoesNotExist:
                return Response({"detail": "Organization not found."}, status=status.HTTP_404_NOT_FOUND)

            if Membership.objects.filter(organization=org, user=request.user).exists():
                return Response({"detail": "Already a member."}, status=status.HTTP_400_BAD_REQUEST)

            if JoinRequest.objects.filter(
                organization=org, user=request.user, status=JoinRequest.STATUS_PENDING
            ).exists():
                return Response({"detail": "Application already pending."}, status=status.HTTP_400_BAD_REQUEST)

            try:
                JoinRequest.objects.create(
                    organization=org, user=request.user, status=JoinRequest.STATUS_PENDING
                )
            except IntegrityError:
                return Response({"detail": "Application already pending."}, status=status.HTTP_400_BAD_REQUEST)

        return Response({"detail": "Application submitted."}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def requests(self, request, pk=None):
        org = self.get_object()
        self._require_admin(org)
        pending = org.join_requests.filter(status=JoinRequest.STATUS_PENDING).select_related("user")
        return Response(JoinRequestSerializer(pending, many=True).data)

    def _resolve_request(self, req_id, approve):
        org = self.get_object()
        self._require_admin(org)
        with transaction.atomic():
            Organization.objects.select_for_update().get(pk=org.pk)
            jr = org.join_requests.filter(id=req_id, status=JoinRequest.STATUS_PENDING).first()
            if not jr:
                return Response({"detail": "Join request not found."}, status=status.HTTP_404_NOT_FOUND)
            jr.status = JoinRequest.STATUS_APPROVED if approve else JoinRequest.STATUS_REJECTED
            jr.save(update_fields=["status", "updated_at"])
            if approve:
                Membership.objects.get_or_create(
                    organization=org, user=jr.user, defaults={"role": Membership.ROLE_MEMBER}
                )
        return Response({"detail": "Member approved." if approve else "Request rejected."})

    @action(detail=True, methods=["post"], url_path="requests/(?P<req_id>[^/.]+)/approve")
    def approve_request(self, request, pk=None, req_id=None):
        return self._resolve_request(req_id, approve=True)

    @action(detail=True, methods=["post"], url_path="requests/(?P<req_id>[^/.]+)/reject")
    def reject_request(self, request, pk=None, req_id=None):
        return self._resolve_request(req_id, approve=False)

    @action(detail=False, methods=["post"], throttle_classes=[JoinRateThrottle])
    def join(self, request):
        serializer = JoinOrganizationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data["invite_code"].strip()
        with transaction.atomic():
            try:
                org = Organization.objects.select_for_update().get(invite_code=code)
            except Organization.DoesNotExist:
                org = Organization.objects.select_for_update().filter(invite_code=code.upper()).first()
                if not org:
                    return Response({"detail": "Invalid invite code."}, status=status.HTTP_404_NOT_FOUND)

            _, created = Membership.objects.get_or_create(
                organization=org, user=request.user, defaults={"role": Membership.ROLE_MEMBER}
            )
            if not created:
                return Response({"detail": "Already a member of this organization."}, status=status.HTTP_400_BAD_REQUEST)

            JoinRequest.objects.filter(
                organization=org, user=request.user, status=JoinRequest.STATUS_PENDING
            ).update(status=JoinRequest.STATUS_APPROVED)

        return Response(OrganizationSerializer(org, context={"request": request}).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"])
    def members(self, request, pk=None):
        org = self.get_object()
        memberships = org.memberships.select_related("user").all()
        return Response(MembershipSerializer(memberships, many=True).data)

    @action(detail=True, methods=["patch"], url_path="members/(?P<membership_id>[^/.]+)")
    def update_member_role(self, request, pk=None, membership_id=None):
        org = self.get_object()
        self._require_admin(org)
        role = request.data.get("role")
        valid_roles = {Membership.ROLE_ADMIN, Membership.ROLE_MEMBER, Membership.ROLE_VIEWER}
        if role not in valid_roles:
            return Response({"detail": "Invalid role."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            Organization.objects.select_for_update().get(pk=org.pk)
            membership = org.memberships.select_for_update().filter(id=membership_id).first()
            if not membership:
                return Response({"detail": "Member not found."}, status=status.HTTP_404_NOT_FOUND)

            if membership.user_id == org.created_by_id and request.user.id != org.created_by_id:
                raise PermissionDenied("Only the organization creator can change their own role.")

            if membership.role == Membership.ROLE_ADMIN and role != Membership.ROLE_ADMIN:
                if org.memberships.filter(role=Membership.ROLE_ADMIN).count() <= 1:
                    return Response(
                        {"detail": "Cannot demote the last admin of the organization."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            membership.role = role
            membership.save(update_fields=["role"])
        return Response(MembershipSerializer(membership).data)

    @action(detail=True, methods=["delete"], url_path="members/(?P<membership_id>[^/.]+)/remove")
    def remove_member(self, request, pk=None, membership_id=None):
        org = self.get_object()
        self._require_admin(org)
        with transaction.atomic():
            Organization.objects.select_for_update().get(pk=org.pk)
            membership = org.memberships.select_for_update().filter(id=membership_id).first()
            if not membership:
                return Response({"detail": "Member not found."}, status=status.HTTP_404_NOT_FOUND)

            if membership.user_id == org.created_by_id and request.user.id != org.created_by_id:
                raise PermissionDenied("Only the organization creator can remove themselves.")

            if membership.role == Membership.ROLE_ADMIN and org.memberships.filter(role=Membership.ROLE_ADMIN).count() <= 1:
                return Response(
                    {"detail": "Cannot remove the last admin of the organization."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            GoalMember.objects.filter(goal__organization=org, user_id=membership.user_id).delete()
            membership.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
