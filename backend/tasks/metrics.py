from collections import defaultdict
from django.utils import timezone
from .models import Task


def build_subtask_counts(task_list):
    counts = defaultdict(lambda: [0, 0])
    for t in task_list:
        if t.parent_id:
            counts[t.parent_id][0] += 1
            if t.status == Task.STATUS_DONE:
                counts[t.parent_id][1] += 1
    return counts


def compute_completion_metrics(task_list, subtask_counts=None, now=None):
    now = now or timezone.now()
    if subtask_counts is None:
        subtask_counts = build_subtask_counts(task_list)
    total = len(task_list)
    done_total = 0
    good_count = 0
    avg_count = 0
    low_count = 0
    completed_on_time = 0
    completed_avg = 0
    completed_late = 0
    completed_no_deadline = 0
    overdue_grace = 0
    overdue_incomplete = 0
    pending_active = 0
    tasks_with_deadline = 0
    completeness_sum = 0

    for t in task_list:
        sub_total, sub_done = subtask_counts.get(t.id, (0, 0))
        completeness_sum += t.get_completion_percent(subtask_total=sub_total, subtask_done=sub_done)
        ds = t.get_deadline_status(now=now)
        if t.due_date:
            tasks_with_deadline += 1
        if t.status == Task.STATUS_DONE:
            done_total += 1
        if ds == "completed_on_time":
            completed_on_time += 1
            good_count += 1
        elif ds == "completed_avg":
            completed_avg += 1
            avg_count += 1
        elif ds == "completed_late":
            completed_late += 1
            low_count += 1
        elif ds == "completed":
            completed_no_deadline += 1
        elif ds == "overdue_grace":
            overdue_grace += 1
            avg_count += 1
        elif ds == "overdue":
            overdue_incomplete += 1
            low_count += 1
        else:
            pending_active += 1

    rated_tasks = good_count + avg_count + low_count
    weighted_sum = (
        good_count * Task.RATING_WEIGHTS[Task.RATING_GOOD]
        + avg_count * Task.RATING_WEIGHTS[Task.RATING_AVERAGE]
        + low_count * Task.RATING_WEIGHTS[Task.RATING_LOW]
    )
    success_ratio = round(weighted_sum / rated_tasks, 1) if rated_tasks else None
    return {
        "total_tasks": total,
        "done_tasks": done_total,
        "open_tasks": total - done_total,
        "completed_on_time": completed_on_time,
        "completed_avg": completed_avg,
        "completed_late": completed_late,
        "completed_no_deadline": completed_no_deadline,
        "overdue_grace": overdue_grace,
        "overdue_incomplete": overdue_incomplete,
        "pending_active": pending_active,
        "tasks_with_deadline": tasks_with_deadline,
        "evaluated_deadlined_tasks": rated_tasks,
        "good_count": good_count,
        "avg_count": avg_count,
        "low_count": low_count,
        "completion_rate": round((done_total / total) * 100, 1) if total else 0.0,
        "success_ratio": success_ratio,
        "on_time_success_ratio": success_ratio,
        "avg_completeness": round(completeness_sum / total, 1) if total else 0.0,
    }


def section_metrics_fields(task_list, now=None):
    m = compute_completion_metrics(task_list, now=now)
    return {
        "task_count": m["total_tasks"],
        "completed_task_count": m["done_tasks"],
        "completeness_percent": m["avg_completeness"],
        "completion_rate": m["completion_rate"],
        "success_ratio": m["success_ratio"],
        "good_count": m["good_count"],
        "avg_count": m["avg_count"],
        "low_count": m["low_count"],
        "evaluated_deadlined_tasks": m["evaluated_deadlined_tasks"],
    }
