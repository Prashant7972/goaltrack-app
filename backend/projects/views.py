from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from organizations.mixins import OrgScopedViewSet, parse_positive_int
from tasks.models import Task
from .models import Project, Sprint
from .serializers import ProjectSerializer, SprintSerializer


class ProjectViewSet(OrgScopedViewSet):
    queryset = Project.objects.all()
    serializer_class = ProjectSerializer

    def perform_create(self, serializer):
        try:
            super().perform_create(serializer)
        except IntegrityError:
            raise ValidationError({"key": "A project with this key already exists in this organization."})

    def perform_update(self, serializer):
        try:
            super().perform_update(serializer)
        except IntegrityError:
            raise ValidationError({"key": "A project with this key already exists in this organization."})


class SprintViewSet(OrgScopedViewSet):
    queryset = Sprint.objects.select_related("project").all()
    serializer_class = SprintSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        project_id = self.request.query_params.get("project")
        if project_id:
            qs = qs.filter(project_id=parse_positive_int(project_id, "project"))
        return qs

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        sprint = self.get_object()
        self._verify_org_membership(sprint.organization, require_write=True)
        with transaction.atomic():
            Project.objects.select_for_update().get(pk=sprint.project_id)
            sprint = Sprint.objects.select_for_update().get(pk=sprint.pk)
            if sprint.status == Sprint.STATUS_COMPLETED:
                return Response({"detail": "Completed sprint cannot be restarted."}, status=status.HTTP_400_BAD_REQUEST)
            if Sprint.objects.filter(project=sprint.project, status=Sprint.STATUS_ACTIVE).exclude(pk=sprint.pk).exists():
                return Response(
                    {"detail": "Another sprint is already active in this project."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            sprint.status = Sprint.STATUS_ACTIVE
            sprint.save(update_fields=["status"])
        return Response(SprintSerializer(sprint).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        sprint = self.get_object()
        self._verify_org_membership(sprint.organization, require_write=True)
        with transaction.atomic():
            sprint = Sprint.objects.select_for_update().get(pk=sprint.pk)
            sprint.status = Sprint.STATUS_COMPLETED
            sprint.save(update_fields=["status"])
            sprint.tasks.exclude(status=Task.STATUS_DONE).update(sprint=None)
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                f"org_{sprint.organization_id}_board",
                {"type": "board_updated", "task_id": None},
            )
        return Response(SprintSerializer(sprint).data)
