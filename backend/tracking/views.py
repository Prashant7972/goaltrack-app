from collections import defaultdict
from datetime import timedelta
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from goals.models import Goal
from organizations.mixins import OrgScopedViewSet, parse_positive_int
from organizations.models import Membership
from projects.models import Project, Sprint
from tasks.metrics import build_subtask_counts, compute_completion_metrics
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

        now = timezone.now()
        today = now.date()
        days = [today - timedelta(days=i) for i in range(6, -1, -1)]
        logs_by_day = {
            row["date"]: float(row["total"] or 0)
            for row in visible_logs.filter(date__gte=days[0]).values("date").annotate(total=Sum("hours"))
        }
        daily_volume = [
            {"date": d.isoformat(), "day": d.strftime("%a"), "hours": logs_by_day.get(d, 0)}
            for d in days
        ]

        tasks_qs = (
            Task.objects.filter(organization_id=org_id)
            .filter(Q(assignee=request.user) | Q(subgoal__goal__owner=request.user))
            .select_related("assignee", "project")
        )
        task_list = list(tasks_qs)
        total_tasks = len(task_list)
        status_counts = {
            "todo": sum(1 for t in task_list if t.status == Task.STATUS_TODO),
            "in_progress": sum(1 for t in task_list if t.status == Task.STATUS_IN_PROGRESS),
            "in_review": sum(1 for t in task_list if t.status == Task.STATUS_IN_REVIEW),
            "done": sum(1 for t in task_list if t.status == Task.STATUS_DONE),
        }

        subtask_counts = build_subtask_counts(task_list)
        completion_summary = compute_completion_metrics(task_list, subtask_counts, now=now)
        total_estimated_hours = float(sum(t.duration_hours or 0 for t in task_list))
        total_logged_hours = float(visible_logs.aggregate(total=Sum("hours"))["total"] or 0)
        total_goals = Goal.objects.filter(organization_id=org_id).count()

        completed_sprints = Sprint.objects.filter(
            organization_id=org_id, status=Sprint.STATUS_COMPLETED
        ).select_related("project")[:6]
        sprint_velocity = []
        for s in reversed(list(completed_sprints)):
            sprint_tasks = [t for t in task_list if t.sprint_id == s.id]
            sprint_velocity.append(
                {
                    "id": s.id,
                    "name": f"{s.project.key}: {s.name}",
                    "total_points": sum(t.story_points or 0 for t in sprint_tasks),
                    "completed_points": sum(
                        t.story_points or 0 for t in sprint_tasks if t.status == Task.STATUS_DONE
                    ),
                    "completed_tasks": sum(1 for t in sprint_tasks if t.status == Task.STATUS_DONE),
                    "total_tasks": len(sprint_tasks),
                }
            )

        grouped_by_project = defaultdict(list)
        for t in task_list:
            grouped_by_project[t.project_id].append(t)

        project_breakdown = []
        for proj in Project.objects.filter(organization_id=org_id).order_by("key", "name"):
            proj_tasks = grouped_by_project.get(proj.id, [])
            pm = compute_completion_metrics(proj_tasks, subtask_counts, now=now)
            project_breakdown.append(
                {
                    "project_id": proj.id,
                    "project_key": proj.key,
                    "project_name": proj.name,
                    "total_tasks": pm["total_tasks"],
                    "done_tasks": pm["done_tasks"],
                    "open_tasks": pm["open_tasks"],
                    "completeness_percent": pm["avg_completeness"],
                    "completion_rate": pm["completion_rate"],
                    "success_ratio": pm["success_ratio"],
                    "good_count": pm["good_count"],
                    "avg_count": pm["avg_count"],
                    "low_count": pm["low_count"],
                    "completed_on_time": pm["completed_on_time"],
                    "completed_avg": pm["completed_avg"],
                    "completed_late": pm["completed_late"],
                    "overdue_grace": pm["overdue_grace"],
                    "overdue_incomplete": pm["overdue_incomplete"],
                    "evaluated_deadlined_tasks": pm["evaluated_deadlined_tasks"],
                    "estimated_hours": float(sum(t.duration_hours or 0 for t in proj_tasks)),
                    "story_points": sum(t.story_points or 0 for t in proj_tasks),
                }
            )

        grouped_by_assignee = defaultdict(list)
        assignee_names = {}
        for t in task_list:
            key = t.assignee_id
            assignee_names[key] = t.assignee.full_name if t.assignee else "Unassigned"
            grouped_by_assignee[key].append(t)

        assignee_workload = []
        for assignee_id, user_tasks in grouped_by_assignee.items():
            metrics = compute_completion_metrics(user_tasks, subtask_counts, now=now)
            assignee_workload.append(
                {
                    "assignee_id": assignee_id,
                    "name": assignee_names[assignee_id],
                    "open_tasks": metrics["open_tasks"],
                    "done_tasks": metrics["done_tasks"],
                    "total_tasks": metrics["total_tasks"],
                    "completed_on_time": metrics["completed_on_time"],
                    "completed_avg": metrics["completed_avg"],
                    "completed_late": metrics["completed_late"],
                    "overdue_grace": metrics["overdue_grace"],
                    "overdue_tasks": metrics["overdue_incomplete"],
                    "good_count": metrics["good_count"],
                    "avg_count": metrics["avg_count"],
                    "low_count": metrics["low_count"],
                    "completion_rate": metrics["completion_rate"],
                    "success_ratio": metrics["success_ratio"],
                    "on_time_success_ratio": metrics["on_time_success_ratio"],
                    "avg_completeness": metrics["avg_completeness"],
                    "estimated_hours": float(sum(t.duration_hours or 0 for t in user_tasks)),
                    "story_points": sum(t.story_points or 0 for t in user_tasks),
                }
            )
        assignee_workload.sort(key=lambda r: (-r["open_tasks"], r["name"], r["assignee_id"] or 0))

        return Response(
            {
                "daily_volume": daily_volume,
                "total_tasks": total_tasks,
                "total_goals": total_goals,
                "status_counts": status_counts,
                "completion_summary": completion_summary,
                "total_estimated_hours": total_estimated_hours,
                "total_logged_hours": total_logged_hours,
                "sprint_velocity": sprint_velocity,
                "project_breakdown": project_breakdown,
                "assignee_workload": assignee_workload,
            }
        )
