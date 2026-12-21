from rest_framework import serializers
from goals.models import GoalMember
from .models import CalendarEvent, TimeLog


class CalendarEventSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = CalendarEvent
        fields = "__all__"
        read_only_fields = ("id", "created_by", "created_at")
        extra_kwargs = {"description": {"max_length": 5000}}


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
        if task and goal and task.subgoal.goal_id != goal.id:
            raise serializers.ValidationError({"task": "Task does not belong to the selected Goal."})

        request = self.context.get("request")
        if request and request.user.is_authenticated:
            if task and task.assignee_id != request.user.id and task.subgoal.goal.owner_id != request.user.id:
                raise serializers.ValidationError({"task": "You do not have access to log time against this task."})
            if goal and goal.owner_id != request.user.id and not GoalMember.objects.filter(goal=goal, user=request.user).exists():
                raise serializers.ValidationError({"goal": "You must be a member of this Goal to log time against it."})
        return attrs
