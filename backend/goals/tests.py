from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from goals.models import Goal, GoalMember, SubGoal
from organizations.models import Membership, Organization
from projects.models import Project
from tasks.models import Task


class GoalAndSubGoalTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email="gowner@example.com", password="Password123!", full_name="Goal Owner", is_verified=True
        )
        self.member_a = User.objects.create_user(
            email="ga@example.com", password="Password123!", full_name="Member A", is_verified=True
        )
        self.member_b = User.objects.create_user(
            email="gb@example.com", password="Password123!", full_name="Member B", is_verified=True
        )
        self.org_only = User.objects.create_user(
            email="gorg@example.com", password="Password123!", full_name="Org Only", is_verified=True
        )
        self.org = Organization.objects.create(name="Goal Org", created_by=self.owner)
        Membership.objects.create(user=self.owner, organization=self.org, role=Membership.ROLE_ADMIN)
        Membership.objects.create(user=self.member_a, organization=self.org, role=Membership.ROLE_MEMBER)
        Membership.objects.create(user=self.member_b, organization=self.org, role=Membership.ROLE_MEMBER)
        Membership.objects.create(user=self.org_only, organization=self.org, role=Membership.ROLE_MEMBER)

        self.project = Project.objects.create(organization=self.org, name="Core", key="CORE", lead=self.owner)
        self.goal = Goal.objects.create(organization=self.org, project=self.project, title="Launch v1", owner=self.owner)
        GoalMember.objects.create(goal=self.goal, user=self.owner)
        GoalMember.objects.create(goal=self.goal, user=self.member_a)
        GoalMember.objects.create(goal=self.goal, user=self.member_b)
        self.subgoal = SubGoal.objects.create(
            organization=self.org, goal=self.goal, title="API", created_by=self.owner
        )

    def test_goal_member_max_10_and_cannot_remove_creator(self):
        self.client.force_authenticate(user=self.owner)
        remove_owner = self.client.post(
            f"/api/v1/workspace/goals/{self.goal.id}/remove_member/",
            {"user_id": self.owner.id},
            format="json",
        )
        self.assertEqual(remove_owner.status_code, status.HTTP_400_BAD_REQUEST)

        for idx in range(4, 11):
            extra = User.objects.create_user(
                email=f"gextra{idx}@example.com", password="Password123!", full_name=f"Extra {idx}", is_verified=True
            )
            Membership.objects.create(user=extra, organization=self.org, role=Membership.ROLE_MEMBER)
            resp = self.client.post(
                f"/api/v1/workspace/goals/{self.goal.id}/add_member/",
                {"user_id": extra.id},
                format="json",
            )
            self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        eleventh = User.objects.create_user(
            email="gextra11@example.com", password="Password123!", full_name="Extra 11", is_verified=True
        )
        Membership.objects.create(user=eleventh, organization=self.org, role=Membership.ROLE_MEMBER)
        fail = self.client.post(
            f"/api/v1/workspace/goals/{self.goal.id}/add_member/",
            {"user_id": eleventh.id},
            format="json",
        )
        self.assertEqual(fail.status_code, status.HTTP_400_BAD_REQUEST)

    def test_non_owner_cannot_edit_delete_goal_or_manage_members(self):
        self.client.force_authenticate(user=self.member_a)
        self.assertEqual(
            self.client.patch(
                f"/api/v1/workspace/goals/{self.goal.id}/",
                {"title": "Hijacked"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/workspace/goals/{self.goal.id}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/workspace/goals/{self.goal.id}/add_member/",
                {"user_id": self.org_only.id},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_non_goal_member_cannot_manage_subgoals(self):
        self.client.force_authenticate(user=self.org_only)
        self.assertEqual(
            self.client.post(
                "/api/v1/workspace/subgoals/",
                {"organization": self.org.id, "goal": self.goal.id, "title": "Unauthorized"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/workspace/subgoals/{self.subgoal.id}/",
                {"title": "Edited"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/workspace/subgoals/{self.subgoal.id}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_goal_serializer_hides_other_members_private_task_metrics(self):
        Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            title="A Done",
            status=Task.STATUS_DONE,
            assignee=self.member_a,
            created_by=self.owner,
            duration_hours=3.5,
        )

        self.client.force_authenticate(user=self.owner)
        owner_data = self.client.get(f"/api/v1/workspace/goals/{self.goal.id}/").data
        self.assertEqual(owner_data["task_count"], 1)
        self.assertEqual(owner_data["completed_task_count"], 1)
        self.assertEqual(owner_data["total_duration_hours"], 3.5)

        self.client.force_authenticate(user=self.member_b)
        b_data = self.client.get(f"/api/v1/workspace/goals/{self.goal.id}/").data
        self.assertEqual(b_data["task_count"], 0)
        self.assertEqual(b_data["completed_task_count"], 0)
        self.assertEqual(b_data["total_duration_hours"], 0.0)
        self.assertEqual(b_data["completeness_percent"], 0.0)
        self.assertIsNone(b_data["success_ratio"])

    def test_goal_and_subgoal_completeness_and_three_tier_success_ratio(self):
        from datetime import timedelta
        from django.utils import timezone

        now = timezone.now()
        subgoal_2 = SubGoal.objects.create(
            organization=self.org, goal=self.goal, title="UI", created_by=self.owner
        )
        # subgoal 1: 1 Good (100%) + 1 Avg (50%, <=2h late) -> completeness 100%, ratio 75.0%
        Task.objects.create(
            organization=self.org, project=self.project, subgoal=self.subgoal, title="G1 Good",
            status=Task.STATUS_DONE, assignee=self.member_a, created_by=self.owner,
            due_date=now + timedelta(hours=2),
        )
        Task.objects.create(
            organization=self.org, project=self.project, subgoal=self.subgoal, title="G1 Avg",
            status=Task.STATUS_DONE, assignee=self.member_a, created_by=self.owner,
            due_date=now - timedelta(hours=1),
        )
        # subgoal 2: 1 Low (open >2h overdue, in_review=75%) -> completeness 75.0%, ratio 0.0%
        Task.objects.create(
            organization=self.org, project=self.project, subgoal=subgoal_2, title="G2 Low",
            status=Task.STATUS_IN_REVIEW, assignee=self.member_a, created_by=self.owner,
            due_date=now - timedelta(hours=4),
        )

        self.client.force_authenticate(user=self.owner)
        goal_data = self.client.get(f"/api/v1/workspace/goals/{self.goal.id}/").data
        self.assertEqual(goal_data["completeness_percent"], 91.7)
        self.assertEqual(goal_data["success_ratio"], 50.0)
        self.assertEqual(goal_data["good_count"], 1)
        self.assertEqual(goal_data["avg_count"], 1)
        self.assertEqual(goal_data["low_count"], 1)

        sg_list = {
            sg["id"]: sg
            for sg in self.client.get(f"/api/v1/workspace/subgoals/?organization={self.org.id}").data
        }
        self.assertEqual(sg_list[self.subgoal.id]["completeness_percent"], 100.0)
        self.assertEqual(sg_list[self.subgoal.id]["success_ratio"], 75.0)
        self.assertEqual(sg_list[subgoal_2.id]["completeness_percent"], 75.0)
        self.assertEqual(sg_list[subgoal_2.id]["success_ratio"], 0.0)

        # Member B cannot see Member A's tasks in either Goal or SubGoal metrics
        self.client.force_authenticate(user=self.member_b)
        b_sg_list = {
            sg["id"]: sg
            for sg in self.client.get(f"/api/v1/workspace/subgoals/?organization={self.org.id}").data
        }
        self.assertEqual(b_sg_list[self.subgoal.id]["task_count"], 0)
        self.assertIsNone(b_sg_list[self.subgoal.id]["success_ratio"])
