from datetime import timedelta
from django.db.models import Case, IntegerField, Q, Sum, When
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from goals.models import Goal
from organizations.mixins import OrgScopedViewSet, parse_positive_int
from organizations.models import Membership
from projects.models import Sprint
from tasks.models import Task
from .models import CalendarEvent, TimeLog
from .serializers import CalendarEventSerializer, TimeLogSerializer


class CalendarEventViewSet(OrgScopedViewSet):
    queryset = CalendarEvent.objects.all()
    serializer_class = CalendarEventSerializer
    creator_field = "created_by"

    def _require_owner_or_admin(self, instance):
        membership = self._verify_org_membership(instance.organization, require_write=True)
        if instance.created_by_id != self.request.user.id and membership.role != Membership.ROLE_ADMIN:
            raise PermissionDenied("Only the event creator or an admin can modify this event.")

    def perform_update(self, serializer):
        self._require_owner_or_admin(serializer.instance)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._require_owner_or_admin(instance)
        super().perform_destroy(instance)


class TimeLogViewSet(OrgScopedViewSet):
    queryset = TimeLog.objects.select_related("user", "goal", "task").all()
    serializer_class = TimeLogSerializer
    creator_field = "user"

    def get_queryset(self):
        return super().get_queryset().filter(
            Q(user=self.request.user)
            | Q(task__subgoal__goal__owner=self.request.user)
            | Q(task__isnull=True, goal__owner=self.request.user)
        )

    def _require_log_owner_or_admin(self, instance):
        membership = self._verify_org_membership(instance.organization, require_write=True)
        if instance.user_id != self.request.user.id and membership.role != Membership.ROLE_ADMIN:
            raise PermissionDenied("You can only modify your own time logs.")

    def perform_update(self, serializer):
        self._require_log_owner_or_admin(serializer.instance)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._require_log_owner_or_admin(instance)
        super().perform_destroy(instance)


class WorkspaceAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        raw_org_id = request.query_params.get("organization")
        if not raw_org_id:
            return Response({"detail": "organization query parameter is required."}, status=400)
        org_id = parse_positive_int(raw_org_id, "organization")

        if not Membership.objects.filter(organization_id=org_id, user=request.user).exists():
            raise PermissionDenied("You are not a member of this organization.")

        visible_logs = TimeLog.objects.filter(organization_id=org_id).filter(
            Q(user=request.user)
            | Q(task__subgoal__goal__owner=request.user)
            | Q(task__isnull=True, goal__owner=request.user)
        )

        today = timezone.now().date()
        days = [today - timedelta(days=i) for i in range(6, -1, -1)]
        logs_by_day = {
            row["date"]: float(row["total"] or 0)
            for row in visible_logs.filter(date__gte=days[0]).values("date").annotate(total=Sum("hours"))
        }
        daily_volume = [
            {"date": d.isoformat(), "day": d.strftime("%a"), "hours": logs_by_day.get(d, 0)}
            for d in days
        ]

        tasks = Task.objects.filter(organization_id=org_id).filter(
            Q(assignee=request.user) | Q(subgoal__goal__owner=request.user)
        )
        total_tasks = tasks.count()
        status_counts = {
            "todo": tasks.filter(status=Task.STATUS_TODO).count(),
            "in_progress": tasks.filter(status=Task.STATUS_IN_PROGRESS).count(),
            "in_review": tasks.filter(status=Task.STATUS_IN_REVIEW).count(),
            "done": tasks.filter(status=Task.STATUS_DONE).count(),
        }
        total_estimated_hours = float(tasks.aggregate(total=Sum("duration_hours"))["total"] or 0)
        total_logged_hours = float(visible_logs.aggregate(total=Sum("hours"))["total"] or 0)
        total_goals = Goal.objects.filter(organization_id=org_id).count()

        completed_sprints = Sprint.objects.filter(
            organization_id=org_id, status=Sprint.STATUS_COMPLETED
        ).select_related("project")[:6]
        sprint_velocity = []
        for s in reversed(list(completed_sprints)):
            sprint_tasks = tasks.filter(sprint=s)
            sprint_velocity.append(
                {
                    "id": s.id,
                    "name": f"{s.project.key}: {s.name}",
                    "total_points": int(sprint_tasks.aggregate(total=Sum("story_points"))["total"] or 0),
                    "completed_points": int(
                        sprint_tasks.filter(status=Task.STATUS_DONE).aggregate(total=Sum("story_points"))["total"] or 0
                    ),
                    "completed_tasks": sprint_tasks.filter(status=Task.STATUS_DONE).count(),
                    "total_tasks": sprint_tasks.count(),
                }
            )

        workload_rows = (
            tasks.values("assignee__full_name")
            .annotate(
                open_tasks=Sum(Case(When(~Q(status=Task.STATUS_DONE), then=1), default=0, output_field=IntegerField())),
                done_tasks=Sum(Case(When(status=Task.STATUS_DONE, then=1), default=0, output_field=IntegerField())),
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
