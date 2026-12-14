from datetime import timedelta
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models import Case, IntegerField, Q, Sum, When
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from organizations.models import Membership
from .models import CalendarEvent, ChatGroup, Goal, Message, Project, Sprint, Task, TaskActivity, TaskComment, TimeLog
from .serializers import (
    CalendarEventSerializer,
    ChatGroupSerializer,
    GoalSerializer,
    MessageSerializer,
    ProjectSerializer,
    SprintSerializer,
    TaskActivitySerializer,
    TaskCommentSerializer,
    TaskSerializer,
    TimeLogSerializer,
)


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
        extra = {self.creator_field: self.request.user} if getattr(self, "creator_field", None) else {}
        serializer.save(**extra)

    def perform_update(self, serializer):
        self._verify_org_membership(serializer.instance.organization, require_write=True)
        new_org = serializer.validated_data.get("organization")
        if new_org and new_org != serializer.instance.organization:
            self._verify_org_membership(new_org, require_write=True)
        serializer.save()

    def perform_destroy(self, instance):
        self._verify_org_membership(instance.organization, require_write=True)
        instance.delete()


class GoalViewSet(OrgScopedViewSet):
    queryset = Goal.objects.all().order_by("-created_at")
    serializer_class = GoalSerializer
    creator_field = "owner"


class ProjectViewSet(OrgScopedViewSet):
    queryset = Project.objects.all()
    serializer_class = ProjectSerializer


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
            sprint.status = Sprint.STATUS_COMPLETED
            sprint.save(update_fields=["status"])
            sprint.tasks.exclude(status="done").update(sprint=None)
        return Response(SprintSerializer(sprint).data)


class TaskViewSet(OrgScopedViewSet):
    queryset = Task.objects.select_related("project", "sprint", "goal", "assignee", "created_by").all().order_by("-created_at")
    serializer_class = TaskSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        parent_id = self.request.query_params.get("parent")
        if parent_id:
            qs = qs.filter(parent_id=parse_positive_int(parent_id, "parent"))
        project_id = self.request.query_params.get("project")
        if project_id:
            qs = qs.filter(project_id=parse_positive_int(project_id, "project"))
        sprint_id = self.request.query_params.get("sprint")
        if sprint_id == "backlog":
            qs = qs.filter(sprint__isnull=True)
        elif sprint_id:
            qs = qs.filter(sprint_id=parse_positive_int(sprint_id, "sprint"))
        return qs

    def _allocate_issue_key(self, project):
        locked_project = Project.objects.select_for_update().get(pk=project.pk)
        locked_project.issue_counter += 1
        locked_project.save(update_fields=["issue_counter"])
        return f"{locked_project.key}-{locked_project.issue_counter}"

    def _broadcast_board(self, org_id, task_id=None):
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                f"org_{org_id}_board",
                {"type": "board_updated", "task_id": task_id},
            )

    def perform_create(self, serializer):
        self._verify_org_membership(serializer.validated_data["organization"], require_write=True)
        project = serializer.validated_data.get("project")
        with transaction.atomic():
            issue_key = self._allocate_issue_key(project) if project else ""
            task = serializer.save(created_by=self.request.user, issue_key=issue_key)
            TaskActivity.objects.create(task=task, actor=self.request.user, description="created this issue")
        self._broadcast_board(task.organization_id, task.id)

    def perform_update(self, serializer):
        old = serializer.instance
        self._verify_org_membership(old.organization, require_write=True)
        new_org = serializer.validated_data.get("organization")
        if new_org and new_org != old.organization:
            self._verify_org_membership(new_org, require_write=True)

        changes = []
        for field, label in (("status", "status"), ("priority", "priority"), ("labels", "labels")):
            if field in serializer.validated_data and serializer.validated_data[field] != getattr(old, field):
                changes.append(f"changed {label} from '{getattr(old, field) or 'none'}' to '{serializer.validated_data[field] or 'none'}'")
        if "assignee" in serializer.validated_data and serializer.validated_data["assignee"] != old.assignee:
            new_name = serializer.validated_data["assignee"].full_name if serializer.validated_data["assignee"] else "Unassigned"
            changes.append(f"assigned to {new_name}")
        if "sprint" in serializer.validated_data and serializer.validated_data["sprint"] != old.sprint:
            new_sprint = serializer.validated_data["sprint"].name if serializer.validated_data["sprint"] else "Backlog"
            changes.append(f"moved to {new_sprint}")

        with transaction.atomic():
            project = serializer.validated_data.get("project", old.project)
            extra = {}
            if project and (not old.issue_key or project.id != old.project_id):
                extra["issue_key"] = self._allocate_issue_key(project)
            task = serializer.save(**extra)
            for desc in changes:
                TaskActivity.objects.create(task=task, actor=self.request.user, description=desc)
        self._broadcast_board(task.organization_id, task.id)

    def perform_destroy(self, instance):
        org_id, task_id = instance.organization_id, instance.id
        super().perform_destroy(instance)
        self._broadcast_board(org_id, task_id)


class TaskActivityViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = TaskActivitySerializer
    queryset = TaskActivity.objects.select_related("actor", "task").all()

    def get_queryset(self):
        user_orgs = Membership.objects.filter(user=self.request.user).values_list("organization_id", flat=True)
        qs = self.queryset.filter(task__organization_id__in=user_orgs)
        task_id = self.request.query_params.get("task")
        if task_id:
            qs = qs.filter(task_id=parse_positive_int(task_id, "task"))
        return qs


class TaskCommentViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = TaskCommentSerializer
    queryset = TaskComment.objects.select_related("author", "task").all()
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        user_orgs = Membership.objects.filter(user=self.request.user).values_list("organization_id", flat=True)
        qs = self.queryset.filter(task__organization_id__in=user_orgs)
        task_id = self.request.query_params.get("task")
        if task_id:
            qs = qs.filter(task_id=parse_positive_int(task_id, "task"))
        return qs

    def _verify_task_write(self, task):
        membership = Membership.objects.filter(organization=task.organization, user=self.request.user).first()
        if not membership:
            raise PermissionDenied("You are not a member of this organization.")
        if membership.role == Membership.ROLE_VIEWER:
            raise PermissionDenied("Viewers have read-only access in this organization.")
        return membership

    def perform_create(self, serializer):
        self._verify_task_write(serializer.validated_data["task"])
        serializer.save(author=self.request.user)

    def perform_destroy(self, instance):
        membership = self._verify_task_write(instance.task)
        if instance.author_id != self.request.user.id and membership.role != Membership.ROLE_ADMIN:
            raise PermissionDenied("You can only delete your own comments.")
        instance.delete()


class ChatGroupViewSet(OrgScopedViewSet):
    queryset = ChatGroup.objects.all()
    serializer_class = ChatGroupSerializer
    creator_field = "created_by"

    def perform_destroy(self, instance):
        membership = self._verify_org_membership(instance.organization, require_write=True)
        if instance.created_by_id != self.request.user.id and membership.role != Membership.ROLE_ADMIN:
            raise PermissionDenied("Only the group creator or an admin can delete this group.")
        instance.delete()


class MessageViewSet(OrgScopedViewSet):
    queryset = Message.objects.select_related("sender").all()
    serializer_class = MessageSerializer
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

    def perform_destroy(self, instance):
        membership = self._verify_org_membership(instance.organization, require_write=True)
        if instance.sender_id != self.request.user.id and membership.role != Membership.ROLE_ADMIN:
            raise PermissionDenied("You can only delete your own messages.")
        org_id = instance.organization_id
        group_id = instance.group_id
        msg_id = instance.id
        instance.delete()
        channel_layer = get_channel_layer()
        if channel_layer:
            room_name = f"org_{org_id}_group_{group_id or 'general'}"
            async_to_sync(channel_layer.group_send)(
                room_name,
                {"type": "chat_message_deleted", "deleted_id": msg_id},
            )


class CalendarEventViewSet(OrgScopedViewSet):
    queryset = CalendarEvent.objects.all()
    serializer_class = CalendarEventSerializer
    creator_field = "created_by"


class TimeLogViewSet(OrgScopedViewSet):
    queryset = TimeLog.objects.select_related("user", "goal", "task").all()
    serializer_class = TimeLogSerializer
    creator_field = "user"


class WorkspaceAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        raw_org_id = request.query_params.get("organization")
        if not raw_org_id:
            return Response({"detail": "organization query parameter is required."}, status=400)
        org_id = parse_positive_int(raw_org_id, "organization")

        if not Membership.objects.filter(organization_id=org_id, user=request.user).exists():
            raise PermissionDenied("You are not a member of this organization.")

        today = timezone.now().date()
        days = [today - timedelta(days=i) for i in range(6, -1, -1)]
        logs_by_day = {
            row["date"]: float(row["total"] or 0)
            for row in TimeLog.objects.filter(organization_id=org_id, date__gte=days[0])
            .values("date")
            .annotate(total=Sum("hours"))
        }
        daily_volume = [
            {"date": d.isoformat(), "day": d.strftime("%a"), "hours": logs_by_day.get(d, 0)}
            for d in days
        ]

        tasks = Task.objects.filter(organization_id=org_id)
        total_tasks = tasks.count()
        status_counts = {
            "todo": tasks.filter(status="todo").count(),
            "in_progress": tasks.filter(status="in_progress").count(),
            "in_review": tasks.filter(status="in_review").count(),
            "done": tasks.filter(status="done").count(),
        }
        total_estimated_hours = float(tasks.aggregate(total=Sum("duration_hours"))["total"] or 0)
        total_logged_hours = float(TimeLog.objects.filter(organization_id=org_id).aggregate(total=Sum("hours"))["total"] or 0)
        total_goals = Goal.objects.filter(organization_id=org_id).count()

        completed_sprints = Sprint.objects.filter(
            organization_id=org_id, status=Sprint.STATUS_COMPLETED
        ).select_related("project")[:6]
        sprint_velocity = [
            {
                "id": s.id,
                "name": f"{s.project.key}: {s.name}",
                "total_points": int(s.tasks.aggregate(total=Sum("story_points"))["total"] or 0),
                "completed_points": int(s.tasks.filter(status="done").aggregate(total=Sum("story_points"))["total"] or 0),
                "completed_tasks": s.tasks.filter(status="done").count(),
                "total_tasks": s.tasks.count(),
            }
            for s in reversed(list(completed_sprints))
        ]

        workload_rows = (
            tasks.values("assignee__full_name")
            .annotate(
                open_tasks=Sum(Case(When(~Q(status="done"), then=1), default=0, output_field=IntegerField())),
                done_tasks=Sum(Case(When(status="done", then=1), default=0, output_field=IntegerField())),
                estimated_hours=Sum("duration_hours"),
                story_points=Sum("story_points"),
            )
            .order_by("-open_tasks")
        )
        assignee_workload = [
            {
                "name": row["assignee__full_name"] or "Unassigned",
                "open_tasks": row["open_tasks"] or 0,
                "done_tasks": row["done_tasks"] or 0,
                "estimated_hours": float(row["estimated_hours"] or 0),
                "story_points": int(row["story_points"] or 0),
            }
            for row in workload_rows
        ]

        return Response(
            {
                "daily_volume": daily_volume,
                "total_tasks": total_tasks,
                "total_goals": total_goals,
                "status_counts": status_counts,
                "total_estimated_hours": total_estimated_hours,
                "total_logged_hours": total_logged_hours,
                "sprint_velocity": sprint_velocity,
                "assignee_workload": assignee_workload,
            }
        )
