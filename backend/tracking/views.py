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


def _compute_completion_metrics(task_list, subtask_counts, today):
    total = len(task_list)
    done_total = 0
    completed_on_time = 0
    completed_late = 0
    completed_no_deadline = 0
    overdue_incomplete = 0
    pending_active = 0
    tasks_with_deadline = 0
    completeness_sum = 0

    for t in task_list:
        sub_total, sub_done = subtask_counts.get(t.id, (0, 0))
        completeness_sum += t.get_completion_percent(subtask_total=sub_total, subtask_done=sub_done)
        ds = t.get_deadline_status(today=today)
        if t.due_date:
            tasks_with_deadline += 1
        if t.status == Task.STATUS_DONE:
            done_total += 1
        if ds == "completed_on_time":
            completed_on_time += 1
        elif ds == "completed_late":
            completed_late += 1
        elif ds == "completed":
            completed_no_deadline += 1
        elif ds == "overdue":
            overdue_incomplete += 1
        else:
            pending_active += 1

    due_or_completed_with_deadline = completed_on_time + completed_late + overdue_incomplete
    return {
        "total_tasks": total,
        "done_tasks": done_total,
        "open_tasks": total - done_total,
        "completed_on_time": completed_on_time,
        "completed_late": completed_late,
        "completed_no_deadline": completed_no_deadline,
        "overdue_incomplete": overdue_incomplete,
        "pending_active": pending_active,
        "tasks_with_deadline": tasks_with_deadline,
        "evaluated_deadlined_tasks": due_or_completed_with_deadline,
        "completion_rate": round((done_total / total) * 100, 1) if total else 0.0,
        "on_time_success_ratio": (
            round((completed_on_time / due_or_completed_with_deadline) * 100, 1)
            if due_or_completed_with_deadline
            else None
        ),
        "avg_completeness": round(completeness_sum / total, 1) if total else 0.0,
    }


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

        tasks_qs = (
            Task.objects.filter(organization_id=org_id)
            .filter(Q(assignee=request.user) | Q(subgoal__goal__owner=request.user))
            .select_related("assignee")
        )
        task_list = list(tasks_qs)
        total_tasks = len(task_list)
        status_counts = {
            "todo": sum(1 for t in task_list if t.status == Task.STATUS_TODO),
            "in_progress": sum(1 for t in task_list if t.status == Task.STATUS_IN_PROGRESS),
            "in_review": sum(1 for t in task_list if t.status == Task.STATUS_IN_REVIEW),
            "done": sum(1 for t in task_list if t.status == Task.STATUS_DONE),
        }

        subtask_counts = defaultdict(lambda: [0, 0])
        for t in task_list:
            if t.parent_id:
                subtask_counts[t.parent_id][0] += 1
                if t.status == Task.STATUS_DONE:
                    subtask_counts[t.parent_id][1] += 1

        completion_summary = _compute_completion_metrics(task_list, subtask_counts, today)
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

        grouped_by_assignee = defaultdict(list)
        assignee_names = {}
        for t in task_list:
            key = t.assignee_id
            assignee_names[key] = t.assignee.full_name if t.assignee else "Unassigned"
            grouped_by_assignee[key].append(t)

        assignee_workload = []
        for assignee_id, user_tasks in grouped_by_assignee.items():
            metrics = _compute_completion_metrics(user_tasks, subtask_counts, today)
            assignee_workload.append(
                {
                    "assignee_id": assignee_id,
                    "name": assignee_names[assignee_id],
                    "open_tasks": metrics["open_tasks"],
                    "done_tasks": metrics["done_tasks"],
                    "total_tasks": metrics["total_tasks"],
                    "completed_on_time": metrics["completed_on_time"],
                    "completed_late": metrics["completed_late"],
                    "overdue_tasks": metrics["overdue_incomplete"],
                    "completion_rate": metrics["completion_rate"],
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
                "assignee_workload": assignee_workload,
            }
        )
