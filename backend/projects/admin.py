from django.contrib import admin
from .models import Project, Sprint


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("key", "name", "organization", "lead", "issue_counter", "created_at")
    list_filter = ("organization",)
    search_fields = ("key", "name")


@admin.register(Sprint)
class SprintAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "organization", "status", "start_date", "end_date")
    list_filter = ("status", "organization", "project")
