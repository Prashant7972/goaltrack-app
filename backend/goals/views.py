from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from organizations.mixins import OrgScopedViewSet, parse_positive_int
from organizations.models import Membership
from tasks.models import Task
from .models import Goal, GoalMember, SubGoal
from .serializers import GoalMemberSerializer, GoalSerializer, SubGoalSerializer

User = get_user_model()


class GoalViewSet(OrgScopedViewSet):
    queryset = Goal.objects.select_related("project", "owner").all()
    serializer_class = GoalSerializer

    def get_queryset(self):
        user = self.request.user
        visible_tasks = Task.objects.filter(Q(assignee=user) | Q(subgoal__goal__owner=user))
        subgoal_prefetch = Prefetch(
            "subgoals",
            queryset=SubGoal.objects.prefetch_related(
                Prefetch("tasks", queryset=visible_tasks, to_attr="_visible_tasks_list")
            ),
        )
        qs = super().get_queryset().prefetch_related("memberships__user", subgoal_prefetch)
        project_id = self.request.query_params.get("project")
        if project_id:
            qs = qs.filter(project_id=parse_positive_int(project_id, "project"))
        return qs

    def perform_create(self, serializer):
        self._verify_org_membership(serializer.validated_data["organization"], require_write=True)
        with transaction.atomic():
            goal = serializer.save(owner=self.request.user)
            GoalMember.objects.get_or_create(goal=goal, user=self.request.user)

    def perform_update(self, serializer):
        self._require_goal_manager(serializer.instance)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._require_goal_manager(instance)
        instance.delete()

    def _require_goal_manager(self, goal):
        membership = self._verify_org_membership(goal.organization, require_write=True)
        if goal.owner_id != self.request.user.id and membership.role != Membership.ROLE_ADMIN:
            raise PermissionDenied("Only the goal creator or an organization admin can manage this goal.")

    @action(detail=True, methods=["post"])
    def add_member(self, request, pk=None):
        goal = self.get_object()
        self._require_goal_manager(goal)
        user_id = parse_positive_int(request.data.get("user_id"), "user_id")
        target_user = User.objects.filter(id=user_id).first()
        if not target_user or not Membership.objects.filter(organization=goal.organization, user=target_user).exists():
            return Response({"detail": "User must be a member of this organization."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            Goal.objects.select_for_update().get(pk=goal.pk)
            if goal.memberships.filter(user=target_user).exists():
                return Response({"detail": "User is already a member of this goal."}, status=status.HTTP_400_BAD_REQUEST)
            if goal.memberships.count() >= GoalMember.MAX_MEMBERS_PER_GOAL:
                return Response(
                    {"detail": f"A goal can have at most {GoalMember.MAX_MEMBERS_PER_GOAL} members."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                gm = GoalMember.objects.create(goal=goal, user=target_user)
            except IntegrityError:
                return Response({"detail": "User is already a member of this goal."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(GoalMemberSerializer(gm).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def remove_member(self, request, pk=None):
        goal = self.get_object()
        self._require_goal_manager(goal)
        user_id = parse_positive_int(request.data.get("user_id"), "user_id")
        if user_id == goal.owner_id:
            return Response({"detail": "Cannot remove the goal creator."}, status=status.HTTP_400_BAD_REQUEST)
        deleted, _ = goal.memberships.filter(user_id=user_id).delete()
        if not deleted:
            return Response({"detail": "Member not found in this goal."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SubGoalViewSet(OrgScopedViewSet):
    queryset = SubGoal.objects.select_related("goal", "created_by").all()
    serializer_class = SubGoalSerializer
    creator_field = "created_by"

    def get_queryset(self):
        user = self.request.user
        visible_tasks = Task.objects.filter(Q(assignee=user) | Q(subgoal__goal__owner=user))
        qs = super().get_queryset().prefetch_related(
            Prefetch("tasks", queryset=visible_tasks, to_attr="_visible_tasks_list")
        )
        goal_id = self.request.query_params.get("goal")
        if goal_id:
            qs = qs.filter(goal_id=parse_positive_int(goal_id, "goal"))
        return qs

    def _require_goal_participant(self, goal):
        membership = self._verify_org_membership(goal.organization, require_write=True)
        is_allowed = (
            goal.owner_id == self.request.user.id
            or membership.role == Membership.ROLE_ADMIN
            or GoalMember.objects.filter(goal=goal, user=self.request.user).exists()
        )
        if not is_allowed:
            raise PermissionDenied("Only members of this Goal can manage its subgoals.")

    def perform_create(self, serializer):
        self._require_goal_participant(serializer.validated_data["goal"])
        super().perform_create(serializer)

    def perform_update(self, serializer):
        self._require_goal_participant(serializer.instance.goal)
        new_goal = serializer.validated_data.get("goal")
        if new_goal and new_goal.id != serializer.instance.goal_id:
            self._require_goal_participant(new_goal)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._require_goal_participant(instance.goal)
        super().perform_destroy(instance)
