from datetime import datetime, timezone as dt_timezone
from django.db import migrations, models


def date_to_end_of_day(apps, schema_editor):
    Task = apps.get_model("tasks", "Task")
    to_update = []
    for task in Task.objects.exclude(due_date__isnull=True).only("id", "due_date"):
        d = task.due_date
        task.due_date_dt = datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=dt_timezone.utc)
        to_update.append(task)
    if to_update:
        Task.objects.bulk_update(to_update, ["due_date_dt"])


def datetime_to_date(apps, schema_editor):
    Task = apps.get_model("tasks", "Task")
    to_update = []
    for task in Task.objects.exclude(due_date_dt__isnull=True).only("id", "due_date_dt"):
        task.due_date = task.due_date_dt.date()
        to_update.append(task)
    if to_update:
        Task.objects.bulk_update(to_update, ["due_date"])


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0002_task_completed_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="task",
            name="due_date_dt",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(date_to_end_of_day, datetime_to_date),
        migrations.RemoveField(
            model_name="task",
            name="due_date",
        ),
        migrations.RenameField(
            model_name="task",
            old_name="due_date_dt",
            new_name="due_date",
        ),
    ]
