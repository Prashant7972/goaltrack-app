from django.db.models import Q, Sum
from rest_framework import serializers
from goals.models import GoalMember
from organizations.models import Membership
from .models import Task, TaskActivity, TaskComment


class TaskSerializer(serializers.ModelSerializer):
    assignee_name = serializers.CharField(source="assignee.full_name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)
    project_key = serializers.CharField(source="project.key", read_only=True)
    goal_id = serializers.IntegerField(source="subgoal.goal_id", read_only=True)
    goal_title = serializers.CharField(source="subgoal.goal.title", read_only=True)
    subgoal_title = serializers.CharField(source="subgoal.title", read_only=True)
    sprint_name = serializers.CharField(source="sprint.name", read_only=True)
    parent_title = serializers.CharField(source="parent.title", read_only=True)
    display_key = serializers.SerializerMethodField()
    logged_hours = serializers.SerializerMethodField()
    subtask_count = serializers.SerializerMethodField()
    completed_subtask_count = serializers.SerializerMethodField()
    completion_percent = serializers.SerializerMethodField()
    deadline_status = serializers.SerializerMethodField()
    success_rating = serializers.SerializerMethodField()
    comment_count = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = "__all__"
        read_only_fields = ("id", "issue_key", "created_by", "completed_at", "created_at")
        extra_kwargs = {"description": {"max_length": 5000}}

    def get_display_key(self, obj):
        return obj.issue_key or f"ISSUE-{obj.id}"

    def get_logged_hours(self, obj):
        if hasattr(obj, "_logged_hours"):
            return float(obj._logged_hours or 0)
        return float(obj.time_logs.aggregate(total=Sum("hours"))["total"] or 0)

    def _get_visible_subtask_counts(self, obj):
        if hasattr(obj, "_subtask_count") and hasattr(obj, "_completed_subtask_count"):
            return obj._subtask_count, obj._completed_subtask_count
        cached = getattr(obj, "_cached_visible_subtask_counts", None)
        if cached is not None:
            return cached
        qs = obj.subtasks.all()
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            qs = qs.filter(Q(assignee=request.user) | Q(subgoal__goal__owner=request.user))
        total = qs.count()
        done = qs.filter(status=Task.STATUS_DONE).count() if total else 0
        obj._cached_visible_subtask_counts = (total, done)
        return total, done

    def get_subtask_count(self, obj):
        return self._get_visible_subtask_counts(obj)[0]

    def get_completed_subtask_count(self, obj):
        return self._get_visible_subtask_counts(obj)[1]

    def get_completion_percent(self, obj):
        total, done = self._get_visible_subtask_counts(obj)
        return obj.get_completion_percent(subtask_total=total, subtask_done=done)

    def get_deadline_status(self, obj):
        return obj.get_deadline_status()

    def get_success_rating(self, obj):
        return obj.get_success_rating()

    def get_comment_count(self, obj):
        if hasattr(obj, "_comment_count"):
            return obj._comment_count
        return obj.comments.count()

    def validate_duration_hours(self, value):
        if value <= 0:
            raise serializers.ValidationError("Duration hours must be greater than 0.")
        return value

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        subgoal = attrs.get("subgoal") or getattr(self.instance, "subgoal", None)
        project = attrs.get("project") or getattr(self.instance, "project", None)
        sprint = attrs.get("sprint") if "sprint" in attrs else getattr(self.instance, "sprint", None)
        assignee = attrs.get("assignee") or getattr(self.instance, "assignee", None)
        parent = attrs.get("parent") if "parent" in attrs else getattr(self.instance, "parent", None)

        if subgoal:
            if org and subgoal.organization_id != org.id:
                raise serializers.ValidationError({"subgoal": "SubGoal must belong to the same organization."})
            if not project:
                project = subgoal.goal.project
                attrs["project"] = project
            elif subgoal.goal.project_id != project.id:
                raise serializers.ValidationError({"subgoal": "SubGoal must belong to the selected project."})

        if project and org and project.organization_id != org.id:
            raise serializers.ValidationError({"project": "Project must belong to the same organization."})

        if sprint:
            if org and sprint.organization_id != org.id:
                raise serializers.ValidationError({"sprint": "Sprint must belong to the same organization."})
            if project and sprint.project_id != project.id:
                raise serializers.ValidationError({"sprint": "Sprint must belong to the selected project."})

        if assignee:
            if org and not Membership.objects.filter(organization=org, user=assignee).exists():
                raise serializers.ValidationError({"assignee": "Assignee must be a member of this organization."})
            if subgoal and not GoalMember.objects.filter(goal=subgoal.goal, user=assignee).exists():
                raise serializers.ValidationError(
                    {"assignee": "Assignee must be a member of the parent Goal (max 10 members)."}
                )

        if parent:
            if org and parent.organization_id != org.id:
                raise serializers.ValidationError({"parent": "Parent task must belong to the same organization."})
            if self.instance and parent.id == self.instance.id:
                raise serializers.ValidationError({"parent": "A task cannot be its own parent."})
            request = self.context.get("request")
            if request and request.user.is_authenticated:
                if parent.assignee_id != request.user.id and parent.subgoal.goal.owner_id != request.user.id:
                    raise serializers.ValidationError({"parent": "You do not have access to the selected parent task."})
        return attrs


class TaskCommentSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.full_name", read_only=True)
    author_email = serializers.EmailField(source="author.email", read_only=True)

    class Meta:
        model = TaskComment
        fields = "__all__"
        read_only_fields = ("id", "author", "created_at")
        extra_kwargs = {"content": {"max_length": 4000}}


class TaskActivitySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", read_only=True)

    class Meta:
        model = TaskActivity
        fields = "__all__"
        read_only_fields = ("id", "actor", "created_at")
