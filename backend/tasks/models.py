from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone
from goals.models import SubGoal
from organizations.models import Organization
from projects.models import Project, Sprint


class Task(models.Model):
    STATUS_TODO = "todo"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_IN_REVIEW = "in_review"
    STATUS_DONE = "done"
    STATUS_CHOICES = [
        (STATUS_TODO, "To Do"),
        (STATUS_IN_PROGRESS, "In Progress"),
        (STATUS_IN_REVIEW, "In Review"),
        (STATUS_DONE, "Done"),
    ]
    STATUS_PROGRESS = {
        STATUS_TODO: 0,
        STATUS_IN_PROGRESS: 50,
        STATUS_IN_REVIEW: 75,
        STATUS_DONE: 100,
    }
    RATING_GOOD = "good"
    RATING_AVERAGE = "average"
    RATING_LOW = "low"
    RATING_WEIGHTS = {
        RATING_GOOD: 100,
        RATING_AVERAGE: 50,
        RATING_LOW: 0,
    }
    GRACE_PERIOD = timedelta(hours=2)
    PRIORITY_CHOICES = [
        ("low", "Low"),
        ("medium", "Medium"),
        ("high", "High"),
    ]
    ISSUE_TYPE_CHOICES = [
        ("story", "Story"),
        ("task", "Task"),
        ("bug", "Bug"),
        ("subtask", "Subtask"),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="tasks")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tasks")
    subgoal = models.ForeignKey(SubGoal, on_delete=models.CASCADE, related_name="tasks")
    sprint = models.ForeignKey(Sprint, on_delete=models.SET_NULL, null=True, blank=True, related_name="tasks")
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="subtasks"
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assigned_tasks"
    )
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_tasks")
    issue_key = models.CharField(max_length=25, blank=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    issue_type = models.CharField(max_length=20, choices=ISSUE_TYPE_CHOICES, default="task")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_TODO)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default="medium")
    duration_hours = models.DecimalField(max_digits=5, decimal_places=2, default=1.0)
    story_points = models.PositiveIntegerField(null=True, blank=True)
    labels = models.CharField(max_length=255, blank=True)
    due_date = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.status == self.STATUS_DONE and self.completed_at is None:
            self.completed_at = timezone.now()
            if "update_fields" in kwargs and kwargs["update_fields"] is not None:
                kwargs["update_fields"] = list(set(kwargs["update_fields"]) | {"completed_at"})
        elif self.status != self.STATUS_DONE and self.completed_at is not None:
            self.completed_at = None
            if "update_fields" in kwargs and kwargs["update_fields"] is not None:
                kwargs["update_fields"] = list(set(kwargs["update_fields"]) | {"completed_at"})
        super().save(*args, **kwargs)

    def get_completion_percent(self, subtask_total=None, subtask_done=None):
        if self.status == self.STATUS_DONE:
            return 100
        if subtask_total is None:
            subtask_total = self.subtasks.count()
            subtask_done = self.subtasks.filter(status=self.STATUS_DONE).count() if subtask_total else 0
        if subtask_total > 0:
            return round((subtask_done / subtask_total) * 100)
        return self.STATUS_PROGRESS.get(self.status, 0)

    def get_deadline_status(self, now=None):
        now = now or timezone.now()
        if self.status == self.STATUS_DONE:
            if not self.due_date or self.completed_at is None:
                return "completed"
            delay = self.completed_at - self.due_date
            if delay <= timedelta(0):
                return "completed_on_time"
            if delay <= self.GRACE_PERIOD:
                return "completed_avg"
            return "completed_late"
        if self.due_date:
            delay = now - self.due_date
            if delay > self.GRACE_PERIOD:
                return "overdue"
            if delay > timedelta(0):
                return "overdue_grace"
        return "in_progress"

    def get_success_rating(self, now=None):
        ds = self.get_deadline_status(now=now)
        if ds == "completed_on_time":
            return self.RATING_GOOD
        if ds in ("completed_avg", "overdue_grace"):
            return self.RATING_AVERAGE
        if ds in ("completed_late", "overdue"):
            return self.RATING_LOW
        return None

    def __str__(self):
        return f"{self.issue_key or self.id}: {self.title}"


class TaskComment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="task_comments")
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.author.email} on {self.task.title}"


class TaskActivity(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="activities")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="task_activities")
    description = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.actor.email}: {self.description}"
