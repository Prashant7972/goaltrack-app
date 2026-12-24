from django.conf import settings
from django.db import models
from organizations.models import Organization
from projects.models import Project


class Goal(models.Model):
    STATUS_CHOICES = [
        ("planned", "Planned"),
        ("in_progress", "In Progress"),
        ("completed", "Completed"),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="goals")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="goals")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_goals")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="planned")
    progress = models.IntegerField(default=0)
    target_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.project.key}: {self.title}"


class GoalMember(models.Model):
    MAX_MEMBERS_PER_GOAL = 10

    goal = models.ForeignKey(Goal, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="goal_memberships")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("goal", "user")

    def __str__(self):
        return f"{self.user.email} in {self.goal.title}"


class SubGoal(models.Model):
    STATUS_CHOICES = Goal.STATUS_CHOICES

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="subgoals")
    goal = models.ForeignKey(Goal, on_delete=models.CASCADE, related_name="subgoals")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_subgoals")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="planned")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.goal.title} -> {self.title}"
