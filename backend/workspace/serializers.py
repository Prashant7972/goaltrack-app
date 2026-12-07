from django.db.models import Sum
from rest_framework import serializers
from organizations.models import Membership
from .models import CalendarEvent, ChatGroup, Goal, Message, Task, TimeLog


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


class TaskSerializer(serializers.ModelSerializer):
    assignee_name = serializers.CharField(source="assignee.full_name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)
    goal_title = serializers.CharField(source="goal.title", read_only=True)
    logged_hours = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = "__all__"
        read_only_fields = ("id", "created_by", "created_at")

    def get_logged_hours(self, obj):
        return float(obj.time_logs.aggregate(total=Sum("hours"))["total"] or 0)

    def validate_duration_hours(self, value):
        if value <= 0:
            raise serializers.ValidationError("Duration hours must be greater than 0.")
        return value

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        goal = attrs.get("goal") if "goal" in attrs else getattr(self.instance, "goal", None)
        assignee = attrs.get("assignee") if "assignee" in attrs else getattr(self.instance, "assignee", None)

        if goal and org and goal.organization_id != org.id:
            raise serializers.ValidationError({"goal": "Linked goal must belong to the same organization."})
        if assignee and org and not Membership.objects.filter(organization=org, user=assignee).exists():
            raise serializers.ValidationError({"assignee": "Assignee must be a member of this organization."})
        return attrs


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
