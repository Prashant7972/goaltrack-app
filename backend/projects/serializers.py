import re
from django.db.models import Q, Sum
from rest_framework import serializers
from organizations.models import Membership
from tasks.metrics import section_metrics_fields
from tasks.models import Task
from .models import Project, Sprint


class ProjectSerializer(serializers.ModelSerializer):
    lead_name = serializers.CharField(source="lead.full_name", read_only=True)
    goal_count = serializers.SerializerMethodField()
    active_sprint_name = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = "__all__"
        read_only_fields = ("id", "issue_counter", "created_at")
        extra_kwargs = {"description": {"max_length": 5000}}

    def validate_key(self, value):
        cleaned = value.strip().upper()
        if not re.match(r"^[A-Z0-9]{2,10}$", cleaned):
            raise serializers.ValidationError("Project key must be 2–10 uppercase letters or digits (e.g. GT, ENG).")
        return cleaned

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        key = attrs.get("key") or getattr(self.instance, "key", None)
        lead = attrs.get("lead") if "lead" in attrs else getattr(self.instance, "lead", None)
        if org and key:
            qs = Project.objects.filter(organization=org, key=key)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError({"key": "A project with this key already exists in this organization."})
        if lead and org and not Membership.objects.filter(organization=org, user=lead).exists():
            raise serializers.ValidationError({"lead": "Project lead must be a member of this organization."})
        return attrs

    def _get_visible_tasks(self, obj):
        if hasattr(obj, "_visible_tasks_list"):
            return obj._visible_tasks_list
        qs = obj.tasks.all()
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            qs = qs.filter(Q(assignee=request.user) | Q(subgoal__goal__owner=request.user))
        return list(qs)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data.update(section_metrics_fields(self._get_visible_tasks(instance)))
        return data

    def get_goal_count(self, obj):
        if hasattr(obj, "_goal_count"):
            return obj._goal_count
        return obj.goals.count()

    def get_active_sprint_name(self, obj):
        if hasattr(obj, "_active_sprints"):
            return obj._active_sprints[0].name if obj._active_sprints else None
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
        extra_kwargs = {"goal": {"max_length": 5000}}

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
        if hasattr(obj, "_task_count"):
            return obj._task_count
        return obj.tasks.count()

    def get_completed_task_count(self, obj):
        if hasattr(obj, "_completed_task_count"):
            return obj._completed_task_count
        return obj.tasks.filter(status=Task.STATUS_DONE).count()

    def get_total_story_points(self, obj):
        if hasattr(obj, "_total_story_points"):
            return int(obj._total_story_points or 0)
        return int(obj.tasks.aggregate(total=Sum("story_points"))["total"] or 0)
