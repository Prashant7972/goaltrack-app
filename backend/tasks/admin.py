from django.contrib import admin
from .models import Task, TaskActivity, TaskComment


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("issue_key", "title", "subgoal", "project", "assignee", "created_by", "status", "priority")
    list_filter = ("status", "priority", "issue_type", "organization", "project")
    search_fields = ("issue_key", "title")


@admin.register(TaskComment)
class TaskCommentAdmin(admin.ModelAdmin):
    list_display = ("task", "author", "created_at")


@admin.register(TaskActivity)
class TaskActivityAdmin(admin.ModelAdmin):
    list_display = ("task", "actor", "description", "created_at")
