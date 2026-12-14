import re
from django.db.models import Sum
from rest_framework import serializers
from organizations.models import Membership
from .models import CalendarEvent, ChatGroup, Goal, Message, Project, Sprint, Task, TaskActivity, TaskComment, TimeLog


class GoalSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.full_name", read_only=True)
    task_count = serializers.SerializerMethodField()
    completed_task_count = serializers.SerializerMethodField()
    total_duration_hours = serializers.SerializerMethodField()
    logged_hours = serializers.SerializerMethodField()

    class Meta:
        model = Goal
        fields = "__all__"
        read_only_fields = ("id", "owner", "created_at")

    def validate_progress(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError("Progress must be between 0 and 100.")
        return value

    def get_task_count(self, obj):
        return obj.tasks.count()

    def get_completed_task_count(self, obj):
        return obj.tasks.filter(status="done").count()

    def get_total_duration_hours(self, obj):
        return float(obj.tasks.aggregate(total=Sum("duration_hours"))["total"] or 0)

    def get_logged_hours(self, obj):
        direct_logs = obj.time_logs.aggregate(total=Sum("hours"))["total"] or 0
        task_logs = TimeLog.objects.filter(task__goal=obj, goal__isnull=True).aggregate(total=Sum("hours"))["total"] or 0
        return float(direct_logs) + float(task_logs)


class ProjectSerializer(serializers.ModelSerializer):
    lead_name = serializers.CharField(source="lead.full_name", read_only=True)
    task_count = serializers.SerializerMethodField()
    active_sprint_name = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = "__all__"
        read_only_fields = ("id", "issue_counter", "created_at")

    def validate_key(self, value):
        cleaned = value.strip().upper()
        if not re.match(r"^[A-Z0-9]{2,10}$", cleaned):
            raise serializers.ValidationError("Project key must be 2–10 uppercase letters or digits (e.g. GT, ENG).")
        return cleaned

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        lead = attrs.get("lead") if "lead" in attrs else getattr(self.instance, "lead", None)
        if lead and org and not Membership.objects.filter(organization=org, user=lead).exists():
            raise serializers.ValidationError({"lead": "Project lead must be a member of this organization."})
        return attrs

    def get_task_count(self, obj):
        return obj.tasks.count()

    def get_active_sprint_name(self, obj):
        sprint = obj.sprints.filter(status=Sprint.STATUS_ACTIVE).first()
        return sprint.name if sprint else None


class SprintSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    project_key = serializers.CharField(source="project.key", read_only=True)
    task_count = serializers.SerializerMethodField()
    completed_task_count = serializers.SerializerMethodField()
    total_story_points = serializers.SerializerMethodField()

    class Meta:
        model = Sprint
        fields = "__all__"
        read_only_fields = ("id", "created_at")

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        project = attrs.get("project") or getattr(self.instance, "project", None)
        start_date = attrs.get("start_date") if "start_date" in attrs else getattr(self.instance, "start_date", None)
        end_date = attrs.get("end_date") if "end_date" in attrs else getattr(self.instance, "end_date", None)

        if project and org and project.organization_id != org.id:
            raise serializers.ValidationError({"project": "Project must belong to the same organization."})
        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError({"end_date": "End date cannot be earlier than start date."})
        return attrs

    def get_task_count(self, obj):
        return obj.tasks.count()

    def get_completed_task_count(self, obj):
        return obj.tasks.filter(status="done").count()

    def get_total_story_points(self, obj):
        return int(obj.tasks.aggregate(total=Sum("story_points"))["total"] or 0)


class TaskSerializer(serializers.ModelSerializer):
    assignee_name = serializers.CharField(source="assignee.full_name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)
    goal_title = serializers.CharField(source="goal.title", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)
    project_key = serializers.CharField(source="project.key", read_only=True)
    sprint_name = serializers.CharField(source="sprint.name", read_only=True)
    parent_title = serializers.CharField(source="parent.title", read_only=True)
    display_key = serializers.SerializerMethodField()
    logged_hours = serializers.SerializerMethodField()
    subtask_count = serializers.SerializerMethodField()
    completed_subtask_count = serializers.SerializerMethodField()
    comment_count = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = "__all__"
        read_only_fields = ("id", "issue_key", "created_by", "created_at")

    def get_display_key(self, obj):
        return obj.issue_key or f"ISSUE-{obj.id}"

    def get_logged_hours(self, obj):
        return float(obj.time_logs.aggregate(total=Sum("hours"))["total"] or 0)

    def get_subtask_count(self, obj):
        return obj.subtasks.count()

    def get_completed_subtask_count(self, obj):
        return obj.subtasks.filter(status="done").count()

    def get_comment_count(self, obj):
        return obj.comments.count()

    def validate_duration_hours(self, value):
        if value <= 0:
            raise serializers.ValidationError("Duration hours must be greater than 0.")
        return value

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        goal = attrs.get("goal") if "goal" in attrs else getattr(self.instance, "goal", None)
        assignee = attrs.get("assignee") if "assignee" in attrs else getattr(self.instance, "assignee", None)
        parent = attrs.get("parent") if "parent" in attrs else getattr(self.instance, "parent", None)
        project = attrs.get("project") if "project" in attrs else getattr(self.instance, "project", None)
        sprint = attrs.get("sprint") if "sprint" in attrs else getattr(self.instance, "sprint", None)

        if sprint and not project:
            project = sprint.project
            attrs["project"] = project

        if project and org and project.organization_id != org.id:
            raise serializers.ValidationError({"project": "Project must belong to the same organization."})
        if sprint:
            if org and sprint.organization_id != org.id:
                raise serializers.ValidationError({"sprint": "Sprint must belong to the same organization."})
            if project and sprint.project_id != project.id:
                raise serializers.ValidationError({"sprint": "Sprint must belong to the selected project."})
        if goal and org and goal.organization_id != org.id:
            raise serializers.ValidationError({"goal": "Linked goal must belong to the same organization."})
        if assignee and org and not Membership.objects.filter(organization=org, user=assignee).exists():
            raise serializers.ValidationError({"assignee": "Assignee must be a member of this organization."})
        if parent:
            if org and parent.organization_id != org.id:
                raise serializers.ValidationError({"parent": "Parent task must belong to the same organization."})
            if self.instance and parent.id == self.instance.id:
                raise serializers.ValidationError({"parent": "A task cannot be its own parent."})
        return attrs


class TaskCommentSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.full_name", read_only=True)
    author_email = serializers.EmailField(source="author.email", read_only=True)

    class Meta:
        model = TaskComment
        fields = "__all__"
        read_only_fields = ("id", "author", "created_at")


class TaskActivitySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", read_only=True)

    class Meta:
        model = TaskActivity
        fields = "__all__"
        read_only_fields = ("id", "actor", "created_at")


class ChatGroupSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = ChatGroup
        fields = "__all__"
        read_only_fields = ("id", "created_by", "created_at")


class MessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source="sender.full_name", read_only=True)
    sender_email = serializers.EmailField(source="sender.email", read_only=True)

    class Meta:
        model = Message
        fields = "__all__"
        read_only_fields = ("id", "sender", "created_at")

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        group = attrs.get("group") if "group" in attrs else getattr(self.instance, "group", None)
        if group and org and group.organization_id != org.id:
            raise serializers.ValidationError({"group": "Chat group must belong to the same organization."})
        return attrs


class CalendarEventSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = CalendarEvent
        fields = "__all__"
        read_only_fields = ("id", "created_by", "created_at")


class TimeLogSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.full_name", read_only=True)
    goal_title = serializers.CharField(source="goal.title", read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True)

    class Meta:
        model = TimeLog
        fields = "__all__"
        read_only_fields = ("id", "user", "created_at")

    def validate_hours(self, value):
        if value <= 0:
            raise serializers.ValidationError("Hours must be greater than 0.")
        return value

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        goal = attrs.get("goal") if "goal" in attrs else getattr(self.instance, "goal", None)
        task = attrs.get("task") if "task" in attrs else getattr(self.instance, "task", None)

        if goal and org and goal.organization_id != org.id:
            raise serializers.ValidationError({"goal": "Goal must belong to the same organization."})
        if task and org and task.organization_id != org.id:
            raise serializers.ValidationError({"task": "Task must belong to the same organization."})
        return attrs
