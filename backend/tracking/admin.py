from django.contrib import admin
from .models import CalendarEvent, TimeLog


@admin.register(CalendarEvent)
class CalendarEventAdmin(admin.ModelAdmin):
    list_display = ("title", "organization", "event_date", "start_time", "created_by")
    list_filter = ("organization", "event_date")


@admin.register(TimeLog)
class TimeLogAdmin(admin.ModelAdmin):
    list_display = ("user", "organization", "goal", "task", "hours", "date")
    list_filter = ("organization", "date")
