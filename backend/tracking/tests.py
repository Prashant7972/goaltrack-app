from datetime import date, timedelta

from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from goals.models import Goal, GoalMember, SubGoal
from organizations.models import Membership, Organization
from projects.models import Project, Sprint
from tasks.models import Task
from tracking.models import CalendarEvent, TimeLog


class TrackingAndAnalyticsTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email="trowner@example.com", password="Password123!", full_name="Owner", is_verified=True
        )
        self.member_a = User.objects.create_user(
            email="tra@example.com", password="Password123!", full_name="Member A", is_verified=True
        )
        self.member_b = User.objects.create_user(
            email="trb@example.com", password="Password123!", full_name="Member B", is_verified=True
        )
        self.org = Organization.objects.create(name="Tracking Org", created_by=self.owner)
        Membership.objects.create(user=self.owner, organization=self.org, role=Membership.ROLE_ADMIN)
        Membership.objects.create(user=self.member_a, organization=self.org, role=Membership.ROLE_MEMBER)
        Membership.objects.create(user=self.member_b, organization=self.org, role=Membership.ROLE_MEMBER)

        self.project = Project.objects.create(organization=self.org, name="Core", key="CORE", lead=self.owner)
        self.goal_1 = Goal.objects.create(organization=self.org, project=self.project, title="Goal 1", owner=self.owner)
        self.goal_2 = Goal.objects.create(organization=self.org, project=self.project, title="Goal 2", owner=self.owner)
        for u in (self.owner, self.member_a, self.member_b):
            GoalMember.objects.create(goal=self.goal_1, user=u)
        GoalMember.objects.create(goal=self.goal_2, user=self.owner)
        self.subgoal_1 = SubGoal.objects.create(
            organization=self.org, goal=self.goal_1, title="SG1", created_by=self.owner
        )

        self.sprint = Sprint.objects.create(
            organization=self.org, project=self.project, name="Sprint 1", status=Sprint.STATUS_COMPLETED
        )
        self.task_a = Task.objects.create(
            organization=self.org,
            project=self.project,
            sprint=self.sprint,
            subgoal=self.subgoal_1,
            title="Task A",
            status=Task.STATUS_DONE,
            assignee=self.member_a,
            created_by=self.owner,
            story_points=5,
            duration_hours=4,
        )
        self.log_a = TimeLog.objects.create(
            organization=self.org,
            user=self.member_a,
            goal=self.goal_1,
            task=self.task_a,
            hours=2,
            date=date.today(),
        )

    def test_calendar_event_creator_or_admin_permissions(self):
        ev = CalendarEvent.objects.create(
            organization=self.org, created_by=self.member_a, title="A Meeting", event_date=date.today()
        )
        self.client.force_authenticate(user=self.member_b)
        self.assertEqual(
            self.client.patch(
                f"/api/v1/workspace/events/{ev.id}/",
                {"title": "Hijacked"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/workspace/events/{ev.id}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.client.force_authenticate(user=self.member_a)
        self.assertEqual(
            self.client.delete(f"/api/v1/workspace/events/{ev.id}/").status_code,
            status.HTTP_204_NO_CONTENT,
        )

    def test_timelog_privacy_and_validation(self):
        self.client.force_authenticate(user=self.member_b)
        self.assertEqual(len(self.client.get(f"/api/v1/workspace/timelogs/?organization={self.org.id}").data), 0)

        inaccessible_task = self.client.post(
            "/api/v1/workspace/timelogs/",
            {"organization": self.org.id, "task": self.task_a.id, "hours": 1, "date": date.today().isoformat()},
            format="json",
        )
        self.assertEqual(inaccessible_task.status_code, status.HTTP_400_BAD_REQUEST)

        self.client.force_authenticate(user=self.member_a)
        mismatched_goal = self.client.post(
            "/api/v1/workspace/timelogs/",
            {
                "organization": self.org.id,
                "goal": self.goal_2.id,
                "task": self.task_a.id,
                "hours": 1,
                "date": date.today().isoformat(),
            },
            format="json",
        )
        self.assertEqual(mismatched_goal.status_code, status.HTTP_400_BAD_REQUEST)

    def test_analytics_scopes_logs_and_sprint_velocity_to_visible_tasks(self):
        self.client.force_authenticate(user=self.member_b)
        b_data = self.client.get(f"/api/v1/workspace/analytics/?organization={self.org.id}").data
        self.assertEqual(b_data["total_tasks"], 0)
        self.assertEqual(b_data["total_logged_hours"], 0.0)
        self.assertEqual(b_data["sprint_velocity"][0]["total_points"], 0)
        self.assertEqual(b_data["sprint_velocity"][0]["total_tasks"], 0)

        self.client.force_authenticate(user=self.owner)
        o_data = self.client.get(f"/api/v1/workspace/analytics/?organization={self.org.id}").data
        self.assertEqual(o_data["total_tasks"], 1)
        self.assertEqual(o_data["total_logged_hours"], 2.0)
        self.assertEqual(o_data["sprint_velocity"][0]["completed_points"], 5)
        self.assertEqual(o_data["sprint_velocity"][0]["total_tasks"], 1)

    def test_completion_summary_and_per_assignee_success_ratio(self):
        today = date.today()
        # task_a is done with no due_date -> completed_no_deadline (100%)
        # Add 1 on-time, 1 late, and 1 overdue (50% in_progress) for member_a
        Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal_1,
            title="On Time",
            status=Task.STATUS_DONE,
            assignee=self.member_a,
            created_by=self.owner,
            due_date=today + timedelta(days=1),
        )
        Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal_1,
            title="Late",
            status=Task.STATUS_DONE,
            assignee=self.member_a,
            created_by=self.owner,
            due_date=today - timedelta(days=3),
        )
        Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal_1,
            title="Overdue",
            status=Task.STATUS_IN_PROGRESS,
            assignee=self.member_a,
            created_by=self.owner,
            due_date=today - timedelta(days=1),
        )

        # Member B still sees 0 across completion summary & workload
        self.client.force_authenticate(user=self.member_b)
        b_res = self.client.get(f"/api/v1/workspace/analytics/?organization={self.org.id}").data
        self.assertEqual(b_res["completion_summary"]["total_tasks"], 0)
        self.assertIsNone(b_res["completion_summary"]["on_time_success_ratio"])

        # Owner sees Member A: 4 total, 3 done (75.0%), 3 with deadlines, 1 on-time (33.3%), avg (100+100+100+50)/4 = 87.5%
        self.client.force_authenticate(user=self.owner)
        o_res = self.client.get(f"/api/v1/workspace/analytics/?organization={self.org.id}").data
        cs = o_res["completion_summary"]
        self.assertEqual(cs["total_tasks"], 4)
        self.assertEqual(cs["done_tasks"], 3)
        self.assertEqual(cs["completed_on_time"], 1)
        self.assertEqual(cs["completed_late"], 1)
        self.assertEqual(cs["completed_no_deadline"], 1)
        self.assertEqual(cs["overdue_incomplete"], 1)
        self.assertEqual(cs["tasks_with_deadline"], 3)
        self.assertEqual(cs["completion_rate"], 75.0)
        self.assertEqual(cs["on_time_success_ratio"], 33.3)
        self.assertEqual(cs["avg_completeness"], 87.5)

        row_a = o_res["assignee_workload"][0]
        self.assertEqual(row_a["name"], "Member A")
        self.assertEqual(row_a["completed_on_time"], 1)
        self.assertEqual(row_a["completed_late"], 1)
        self.assertEqual(row_a["overdue_tasks"], 1)
        self.assertEqual(row_a["on_time_success_ratio"], 33.3)
        self.assertEqual(row_a["avg_completeness"], 87.5)

    def test_future_open_deadlines_excluded_from_success_ratio_and_duplicate_names_stay_separate(self):
        today = date.today()
        # Two distinct users sharing the exact same full_name
        rahul_1 = User.objects.create_user(
            email="rahul1@example.com", password="Password123!", full_name="Rahul Sharma", is_verified=True
        )
        rahul_2 = User.objects.create_user(
            email="rahul2@example.com", password="Password123!", full_name="Rahul Sharma", is_verified=True
        )
        for u in (rahul_1, rahul_2):
            Membership.objects.create(user=u, organization=self.org, role=Membership.ROLE_MEMBER)
            GoalMember.objects.create(goal=self.goal_1, user=u)

        # rahul_1: 1 completed on time + 2 future open tasks -> success ratio must be 100.0% (not 33.3%!)
        Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal_1,
            title="R1 Done On Time",
            status=Task.STATUS_DONE,
            assignee=rahul_1,
            created_by=self.owner,
            due_date=today + timedelta(days=2),
        )
        for idx in range(2):
            Task.objects.create(
                organization=self.org,
                project=self.project,
                subgoal=self.subgoal_1,
                title=f"R1 Future {idx}",
                status=Task.STATUS_TODO,
                assignee=rahul_1,
                created_by=self.owner,
                due_date=today + timedelta(days=30),
            )

        # rahul_2: 1 future open task -> success ratio must be None (no due/completed deadlines yet)
        Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal_1,
            title="R2 Future Only",
            status=Task.STATUS_TODO,
            assignee=rahul_2,
            created_by=self.owner,
            due_date=today + timedelta(days=30),
        )

        self.client.force_authenticate(user=self.owner)
        res = self.client.get(f"/api/v1/workspace/analytics/?organization={self.org.id}").data
        # Overall evaluated deadlined tasks: only rahul_1's 1 on-time task (future tasks excluded!)
        cs = res["completion_summary"]
        self.assertEqual(cs["evaluated_deadlined_tasks"], 1)
        self.assertEqual(cs["tasks_with_deadline"], 4)
        self.assertEqual(cs["on_time_success_ratio"], 100.0)

        # Both Rahul Sharma rows remain separate, keyed by assignee_id
        rahul_rows = {r["assignee_id"]: r for r in res["assignee_workload"] if r["name"] == "Rahul Sharma"}
        self.assertEqual(len(rahul_rows), 2)
        self.assertEqual(rahul_rows[rahul_1.id]["total_tasks"], 3)
        self.assertEqual(rahul_rows[rahul_1.id]["on_time_success_ratio"], 100.0)
        self.assertEqual(rahul_rows[rahul_2.id]["total_tasks"], 1)
        self.assertIsNone(rahul_rows[rahul_2.id]["on_time_success_ratio"])
