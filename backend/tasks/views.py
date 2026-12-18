from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models import Q
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from goals.models import GoalMember
from organizations.mixins import OrgScopedViewSet, parse_positive_int
from organizations.models import Membership
from projects.models import Project
from .models import Task, TaskActivity, TaskComment
from .serializers import TaskActivitySerializer, TaskCommentSerializer, TaskSerializer


class TaskViewSet(OrgScopedViewSet):
    queryset = Task.objects.select_related(
        "project", "sprint", "subgoal__goal", "assignee", "created_by"
    ).all()
    serializer_class = TaskSerializer

    def get_queryset(self):
        qs = super().get_queryset().filter(
            Q(assignee=self.request.user) | Q(subgoal__goal__owner=self.request.user)
        )
        parent_id = self.request.query_params.get("parent")
        if parent_id:
            qs = qs.filter(parent_id=parse_positive_int(parent_id, "parent"))
        project_id = self.request.query_params.get("project")
        if project_id:
            qs = qs.filter(project_id=parse_positive_int(project_id, "project"))
        subgoal_id = self.request.query_params.get("subgoal")
        if subgoal_id:
            qs = qs.filter(subgoal_id=parse_positive_int(subgoal_id, "subgoal"))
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
        membership = self._verify_org_membership(serializer.validated_data["organization"], require_write=True)
        subgoal = serializer.validated_data["subgoal"]
        goal = subgoal.goal
        assignee = serializer.validated_data["assignee"]

        is_goal_owner = goal.owner_id == self.request.user.id or membership.role == Membership.ROLE_ADMIN
        is_goal_member = GoalMember.objects.filter(goal=goal, user=self.request.user).exists()

        if not is_goal_owner and not is_goal_member:
            raise PermissionDenied("You must be a member of this Goal to create tasks.")
        if not is_goal_owner and assignee.id != self.request.user.id:
            raise PermissionDenied("Goal members can only create tasks allocated to themselves.")

        project = serializer.validated_data["project"]
        with transaction.atomic():
            issue_key = self._allocate_issue_key(project)
            task = serializer.save(created_by=self.request.user, issue_key=issue_key)
            TaskActivity.objects.create(task=task, actor=self.request.user, description="created this issue")
        self._broadcast_board(task.organization_id, task.id)

    def perform_update(self, serializer):
        old = serializer.instance
        new_org = serializer.validated_data.get("organization")
        if new_org and new_org.id != old.organization_id:
            raise PermissionDenied("Cannot move records between organizations.")

        membership = self._verify_org_membership(old.organization, require_write=True)
        is_goal_owner = old.subgoal.goal.owner_id == self.request.user.id or membership.role == Membership.ROLE_ADMIN
        if not is_goal_owner and old.assignee_id != self.request.user.id:
            raise PermissionDenied("You can only edit tasks allocated to you.")
        if not is_goal_owner and "assignee" in serializer.validated_data and serializer.validated_data["assignee"].id != self.request.user.id:
            raise PermissionDenied("Only the goal creator can reassign tasks to another member.")

        new_subgoal = serializer.validated_data.get("subgoal")
        if new_subgoal and new_subgoal.id != old.subgoal_id:
            new_goal = new_subgoal.goal
            can_move = (
                new_goal.owner_id == self.request.user.id
                or membership.role == Membership.ROLE_ADMIN
                or GoalMember.objects.filter(goal=new_goal, user=self.request.user).exists()
            )
            if not can_move:
                raise PermissionDenied("You must be a member of the target Goal to move this task.")

        changes = []
        for field, label in (("status", "status"), ("priority", "priority"), ("labels", "labels")):
            if field in serializer.validated_data and serializer.validated_data[field] != getattr(old, field):
                changes.append(
                    f"changed {label} from '{getattr(old, field) or 'none'}' to '{serializer.validated_data[field] or 'none'}'"
                )
        if "assignee" in serializer.validated_data and serializer.validated_data["assignee"] != old.assignee:
            changes.append(f"assigned to {serializer.validated_data['assignee'].full_name}")
        if "sprint" in serializer.validated_data and serializer.validated_data["sprint"] != old.sprint:
            new_sprint = serializer.validated_data["sprint"].name if serializer.validated_data["sprint"] else "Backlog"
            changes.append(f"moved to {new_sprint}")

        with transaction.atomic():
            Task.objects.select_for_update().get(pk=old.pk)
            project = serializer.validated_data.get("project", old.project)
            extra = {}
            if not old.issue_key or project.id != old.project_id:
                extra["issue_key"] = self._allocate_issue_key(project)
            task = serializer.save(**extra)
            for desc in changes:
                TaskActivity.objects.create(task=task, actor=self.request.user, description=desc)
        self._broadcast_board(task.organization_id, task.id)

    def perform_destroy(self, instance):
        membership = self._verify_org_membership(instance.organization, require_write=True)
        is_goal_owner = instance.subgoal.goal.owner_id == self.request.user.id or membership.role == Membership.ROLE_ADMIN
        if not is_goal_owner and instance.assignee_id != self.request.user.id:
            raise PermissionDenied("You can only delete your own task.")
        org_id, task_id = instance.organization_id, instance.id
        instance.delete()
        self._broadcast_board(org_id, task_id)


class TaskCommentViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = TaskCommentSerializer
    queryset = TaskComment.objects.select_related("author", "task").all()
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        user_orgs = Membership.objects.filter(user=self.request.user).values_list("organization_id", flat=True)
        qs = self.queryset.filter(task__organization_id__in=user_orgs).filter(
            Q(task__assignee=self.request.user) | Q(task__subgoal__goal__owner=self.request.user)
        )
        task_id = self.request.query_params.get("task")
        if task_id:
            qs = qs.filter(task_id=parse_positive_int(task_id, "task"))
        return qs

    def _verify_task_access(self, task):
        membership = Membership.objects.filter(organization=task.organization, user=self.request.user).first()
        if not membership:
            raise PermissionDenied("You are not a member of this organization.")
        if membership.role == Membership.ROLE_VIEWER:
            raise PermissionDenied("Viewers have read-only access in this organization.")
        if task.assignee_id != self.request.user.id and task.subgoal.goal.owner_id != self.request.user.id:
            raise PermissionDenied("You do not have access to this task.")
        return membership

    def perform_create(self, serializer):
        self._verify_task_access(serializer.validated_data["task"])
        serializer.save(author=self.request.user)

    def perform_destroy(self, instance):
        membership = self._verify_task_access(instance.task)
        if instance.author_id != self.request.user.id and membership.role != Membership.ROLE_ADMIN:
            raise PermissionDenied("You can only delete your own comments.")
        instance.delete()


class TaskActivityViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = TaskActivitySerializer
    queryset = TaskActivity.objects.select_related("actor", "task").all()

    def get_queryset(self):
        user_orgs = Membership.objects.filter(user=self.request.user).values_list("organization_id", flat=True)
        qs = self.queryset.filter(task__organization_id__in=user_orgs).filter(
            Q(task__assignee=self.request.user) | Q(task__subgoal__goal__owner=self.request.user)
        )
        task_id = self.request.query_params.get("task")
        if task_id:
            qs = qs.filter(task_id=parse_positive_int(task_id, "task"))
        return qs
