from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.db.models.functions import Coalesce
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from organizations.mixins import OrgScopedViewSet, parse_positive_int
from organizations.models import Membership
from tasks.models import Task
from .models import Project, Sprint
from .serializers import ProjectSerializer, SprintSerializer


class ProjectViewSet(OrgScopedViewSet):
    queryset = Project.objects.select_related("lead").all()
    serializer_class = ProjectSerializer

    def get_queryset(self):
        user = self.request.user
        visible_tasks = Task.objects.filter(Q(assignee=user) | Q(subgoal__goal__owner=user))
        active_sprints = Sprint.objects.filter(status=Sprint.STATUS_ACTIVE)
        return (
            super()
            .get_queryset()
            .annotate(_goal_count=Count("goals"))
            .prefetch_related(
                Prefetch("tasks", queryset=visible_tasks, to_attr="_visible_tasks_list"),
                Prefetch("sprints", queryset=active_sprints, to_attr="_active_sprints"),
            )
        )

    def _require_project_manager(self, project):
        membership = self._verify_org_membership(project.organization, require_write=True)
        if membership.role != Membership.ROLE_ADMIN and project.lead_id != self.request.user.id:
            raise PermissionDenied("Only organization admins or the project lead can manage this project.")

    def perform_create(self, serializer):
        membership = self._verify_org_membership(serializer.validated_data["organization"], require_write=True)
        if membership.role != Membership.ROLE_ADMIN:
            raise PermissionDenied("Only organization admins can create projects.")
        try:
            super().perform_create(serializer)
        except IntegrityError:
            raise ValidationError({"key": "A project with this key already exists in this organization."})

    def perform_update(self, serializer):
        self._require_project_manager(serializer.instance)
        try:
            super().perform_update(serializer)
        except IntegrityError:
            raise ValidationError({"key": "A project with this key already exists in this organization."})

    def perform_destroy(self, instance):
        self._require_project_manager(instance)
        instance.delete()


class SprintViewSet(OrgScopedViewSet):
    queryset = Sprint.objects.select_related("project").all()
    serializer_class = SprintSerializer

    def _require_sprint_manager(self, project):
        membership = self._verify_org_membership(project.organization, require_write=True)
        if membership.role != Membership.ROLE_ADMIN and project.lead_id != self.request.user.id:
            raise PermissionDenied("Only organization admins or the project lead can manage sprints.")

    def get_queryset(self):
        qs = super().get_queryset()
        project_id = self.request.query_params.get("project")
        if project_id:
            qs = qs.filter(project_id=parse_positive_int(project_id, "project"))
        return qs.annotate(
            _task_count=Count("tasks"),
            _completed_task_count=Count("tasks", filter=Q(tasks__status=Task.STATUS_DONE)),
            _total_story_points=Coalesce(Sum("tasks__story_points"), 0),
        )

    def perform_create(self, serializer):
        self._require_sprint_manager(serializer.validated_data["project"])
        super().perform_create(serializer)

    def perform_update(self, serializer):
        self._require_sprint_manager(serializer.instance.project)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._require_sprint_manager(instance.project)
        instance.delete()

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        sprint = self.get_object()
        self._require_sprint_manager(sprint.project)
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
        self._require_sprint_manager(sprint.project)
        with transaction.atomic():
            sprint = Sprint.objects.select_for_update().get(pk=sprint.pk)
            sprint.status = Sprint.STATUS_COMPLETED
            sprint.save(update_fields=["status"])
            sprint.tasks.exclude(status=Task.STATUS_DONE).update(sprint=None)
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                f"org_{sprint.organization_id}_board_public",
                {"type": "board_updated"},
            )
        return Response(SprintSerializer(sprint).data)
