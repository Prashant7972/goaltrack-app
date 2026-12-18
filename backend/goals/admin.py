from django.contrib import admin
from .models import Goal, GoalMember, SubGoal


@admin.register(Goal)
class GoalAdmin(admin.ModelAdmin):
    list_display = ("title", "project", "organization", "owner", "status", "progress", "target_date")
    list_filter = ("status", "organization", "project")
    search_fields = ("title",)


@admin.register(GoalMember)
class GoalMemberAdmin(admin.ModelAdmin):
    list_display = ("goal", "user", "added_at")
    list_filter = ("goal",)


@admin.register(SubGoal)
class SubGoalAdmin(admin.ModelAdmin):
    list_display = ("title", "goal", "organization", "created_by", "status")
    list_filter = ("status", "organization")
