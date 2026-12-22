from django.db.models import Q
from rest_framework import serializers
from tasks.metrics import section_metrics_fields
from .models import Goal, GoalMember, SubGoal


class GoalMemberSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.full_name", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = GoalMember
        fields = ("id", "goal", "user", "user_name", "user_email", "added_at")
        read_only_fields = ("id", "goal", "added_at")


class SubGoalSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)
    goal_title = serializers.CharField(source="goal.title", read_only=True)

    class Meta:
        model = SubGoal
        fields = "__all__"
        read_only_fields = ("id", "created_by", "created_at")
        extra_kwargs = {"description": {"max_length": 5000}}

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        goal = attrs.get("goal") or getattr(self.instance, "goal", None)
        if goal and org and goal.organization_id != org.id:
            raise serializers.ValidationError({"goal": "Goal must belong to the same organization."})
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


class GoalSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.full_name", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)
    project_key = serializers.CharField(source="project.key", read_only=True)
    members = GoalMemberSerializer(source="memberships", many=True, read_only=True)
    member_count = serializers.SerializerMethodField()
    subgoal_count = serializers.SerializerMethodField()

    class Meta:
        model = Goal
        fields = "__all__"
        read_only_fields = ("id", "owner", "created_at")
        extra_kwargs = {"description": {"max_length": 5000}}

    def validate_progress(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError("Progress must be between 0 and 100.")
        return value

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        project = attrs.get("project") or getattr(self.instance, "project", None)
        if project and org and project.organization_id != org.id:
            raise serializers.ValidationError({"project": "Project must belong to the same organization."})
        return attrs

    def _get_visible_tasks(self, obj):
        subgoals = obj.subgoals.all()
        if subgoals and all(hasattr(sg, "_visible_tasks_list") for sg in subgoals):
            return [t for sg in subgoals for t in sg._visible_tasks_list]
        if not subgoals and getattr(obj, "_prefetched_objects_cache", None) and "subgoals" in obj._prefetched_objects_cache:
            return []
        from tasks.models import Task

        qs = Task.objects.filter(subgoal__goal=obj)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            qs = qs.filter(Q(assignee=request.user) | Q(subgoal__goal__owner=request.user))
        return list(qs)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        visible_tasks = self._get_visible_tasks(instance)
        data.update(section_metrics_fields(visible_tasks))
        data["total_duration_hours"] = float(sum(t.duration_hours or 0 for t in visible_tasks))
        return data

    def get_member_count(self, obj):
        return len(obj.memberships.all())  # nosemgrep: python.sqlalchemy.performance.performance-improvements.len-all-count

    def get_subgoal_count(self, obj):
        return len(obj.subgoals.all())  # nosemgrep: python.sqlalchemy.performance.performance-improvements.len-all-count
