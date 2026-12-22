from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from goals.models import Goal, GoalMember, SubGoal
from organizations.models import Membership, Organization
from projects.models import Project
from tasks.models import Task, TaskComment
from tracking.models import TimeLog


class TaskPermissionsAndVisibilityTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email="towner@example.com", password="Password123!", full_name="Goal Owner", is_verified=True
        )
        self.member_a = User.objects.create_user(
            email="ta@example.com", password="Password123!", full_name="Member A", is_verified=True
        )
        self.member_b = User.objects.create_user(
            email="tb@example.com", password="Password123!", full_name="Member B", is_verified=True
        )
        self.org_only = User.objects.create_user(
            email="torg@example.com", password="Password123!", full_name="Org Only", is_verified=True
        )
        self.viewer = User.objects.create_user(
            email="tviewer@example.com", password="Password123!", full_name="Viewer", is_verified=True
        )

        self.org = Organization.objects.create(name="Task Org", created_by=self.owner)
        Membership.objects.create(user=self.owner, organization=self.org, role=Membership.ROLE_ADMIN)
        self.mem_a = Membership.objects.create(user=self.member_a, organization=self.org, role=Membership.ROLE_MEMBER)
        Membership.objects.create(user=self.member_b, organization=self.org, role=Membership.ROLE_MEMBER)
        Membership.objects.create(user=self.org_only, organization=self.org, role=Membership.ROLE_MEMBER)
        Membership.objects.create(user=self.viewer, organization=self.org, role=Membership.ROLE_VIEWER)

        self.project = Project.objects.create(organization=self.org, name="Core", key="CORE", lead=self.owner)
        self.goal = Goal.objects.create(organization=self.org, project=self.project, title="Launch v1", owner=self.owner)
        GoalMember.objects.create(goal=self.goal, user=self.owner)
        GoalMember.objects.create(goal=self.goal, user=self.member_a)
        GoalMember.objects.create(goal=self.goal, user=self.member_b)
        self.subgoal = SubGoal.objects.create(
            organization=self.org, goal=self.goal, title="API", created_by=self.owner
        )

        self.other_goal = Goal.objects.create(organization=self.org, project=self.project, title="Private Goal", owner=self.owner)
        GoalMember.objects.create(goal=self.other_goal, user=self.owner)
        self.other_subgoal = SubGoal.objects.create(
            organization=self.org, goal=self.other_goal, title="Internal", created_by=self.owner
        )

    def test_task_allocation_rules_issue_keys_and_viewer_readonly(self):
        self.client.force_authenticate(user=self.owner)
        r1 = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "title": "Owner Assigned Task",
                "assignee": self.member_a.id,
                "duration_hours": 4,
            },
            format="json",
        )
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r1.data["issue_key"], "CORE-1")

        self.client.force_authenticate(user=self.member_a)
        r2 = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "title": "Self Task",
                "assignee": self.member_a.id,
                "duration_hours": 2,
            },
            format="json",
        )
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r2.data["issue_key"], "CORE-2")

        assign_other = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "title": "Forbidden Assign",
                "assignee": self.member_b.id,
                "duration_hours": 1,
            },
            format="json",
        )
        self.assertEqual(assign_other.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.org_only)
        non_goal = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "title": "Non Goal Member Task",
                "assignee": self.member_a.id,
                "duration_hours": 1,
            },
            format="json",
        )
        self.assertEqual(non_goal.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.viewer)
        viewer_create = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "title": "Viewer Task",
                "assignee": self.member_a.id,
                "duration_hours": 1,
            },
            format="json",
        )
        self.assertEqual(viewer_create.status_code, status.HTTP_403_FORBIDDEN)

    def test_strict_task_visibility_list_detail_and_parent_check(self):
        task_a = Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            title="Secret Member A Task",
            assignee=self.member_a,
            created_by=self.owner,
        )

        self.client.force_authenticate(user=self.owner)
        self.assertEqual(len(self.client.get(f"/api/v1/workspace/tasks/?organization={self.org.id}").data), 1)

        self.client.force_authenticate(user=self.member_a)
        self.assertEqual(len(self.client.get(f"/api/v1/workspace/tasks/?organization={self.org.id}").data), 1)

        self.client.force_authenticate(user=self.member_b)
        self.assertEqual(len(self.client.get(f"/api/v1/workspace/tasks/?organization={self.org.id}").data), 0)
        self.assertEqual(
            self.client.get(f"/api/v1/workspace/tasks/{task_a.id}/?organization={self.org.id}").status_code,
            status.HTTP_404_NOT_FOUND,
        )
        probe_parent = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "parent": task_a.id,
                "title": "Parent Probe",
                "assignee": self.member_b.id,
                "duration_hours": 1,
            },
            format="json",
        )
        self.assertEqual(probe_parent.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_move_task_to_subgoal_in_unjoined_goal(self):
        task_a = Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            title="Member A Task",
            assignee=self.member_a,
            created_by=self.member_a,
        )
        self.client.force_authenticate(user=self.member_a)
        resp = self.client.patch(
            f"/api/v1/workspace/tasks/{task_a.id}/",
            {"subgoal": self.other_subgoal.id},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        task_a.refresh_from_db()
        self.assertEqual(task_a.subgoal_id, self.subgoal.id)

    def test_task_assignee_must_still_be_org_member(self):
        # Simulate stale GoalMember left behind without org Membership
        self.mem_a.delete()
        self.client.force_authenticate(user=self.owner)
        resp = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "title": "Ex Member Task",
                "assignee": self.member_a.id,
                "duration_hours": 1,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_completed_at_completion_percent_and_deadline_status(self):
        now = timezone.now()
        # Task completed on time -> good rating
        on_time = Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            title="On Time Task",
            assignee=self.member_a,
            created_by=self.owner,
            status=Task.STATUS_TODO,
            due_date=now + timedelta(hours=4),
        )
        self.assertIsNone(on_time.completed_at)
        self.assertEqual(on_time.get_completion_percent(), 0)
        self.assertEqual(on_time.get_deadline_status(now=now), "in_progress")
        self.assertIsNone(on_time.get_success_rating(now=now))

        on_time.status = Task.STATUS_DONE
        on_time.save()
        self.assertIsNotNone(on_time.completed_at)
        self.assertEqual(on_time.get_completion_percent(), 100)
        self.assertEqual(on_time.get_deadline_status(now=now), "completed_on_time")
        self.assertEqual(on_time.get_success_rating(now=now), Task.RATING_GOOD)

        # Reopening clears completed_at
        on_time.status = Task.STATUS_IN_PROGRESS
        on_time.save()
        self.assertIsNone(on_time.completed_at)
        self.assertEqual(on_time.get_completion_percent(), 50)

        # Completed exactly 2 hours late -> average rating (inclusive 2h grace)
        exact_two_h = Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            title="Exact 2h Task",
            assignee=self.member_a,
            created_by=self.owner,
            status=Task.STATUS_DONE,
            due_date=now - timedelta(hours=2),
        )
        exact_two_h.completed_at = now
        exact_two_h.save(update_fields=["completed_at"])
        self.assertEqual(exact_two_h.get_deadline_status(now=now), "completed_avg")
        self.assertEqual(exact_two_h.get_success_rating(now=now), Task.RATING_AVERAGE)

        # Completed > 2 hours late -> low rating
        late = Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            title="Late Task",
            assignee=self.member_a,
            created_by=self.owner,
            status=Task.STATUS_DONE,
            due_date=now - timedelta(hours=2, minutes=1),
        )
        late.completed_at = now
        late.save(update_fields=["completed_at"])
        self.assertEqual(late.get_deadline_status(now=now), "completed_late")
        self.assertEqual(late.get_success_rating(now=now), Task.RATING_LOW)

        # Open task overdue within 2h -> average rating
        grace_open = Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            title="Grace Overdue Task",
            assignee=self.member_a,
            created_by=self.owner,
            status=Task.STATUS_IN_PROGRESS,
            due_date=now - timedelta(hours=1),
        )
        self.assertEqual(grace_open.get_deadline_status(now=now), "overdue_grace")
        self.assertEqual(grace_open.get_success_rating(now=now), Task.RATING_AVERAGE)

        # Open task overdue > 2h -> low rating
        overdue = Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            title="Overdue Task",
            assignee=self.member_a,
            created_by=self.owner,
            status=Task.STATUS_IN_PROGRESS,
            due_date=now - timedelta(hours=3),
        )
        self.assertEqual(overdue.get_deadline_status(now=now), "overdue")
        self.assertEqual(overdue.get_success_rating(now=now), Task.RATING_LOW)

        # Subtask completeness overrides status fallback
        Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            parent=overdue,
            title="Sub 1",
            assignee=self.member_a,
            created_by=self.owner,
            status=Task.STATUS_DONE,
        )
        Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            parent=overdue,
            title="Sub 2",
            assignee=self.member_a,
            created_by=self.owner,
            status=Task.STATUS_TODO,
        )
        self.assertEqual(overdue.get_completion_percent(), 50)

        # Serializer exposes completion_percent, deadline_status, and success_rating cleanly
        self.client.force_authenticate(user=self.member_a)
        detail = self.client.get(f"/api/v1/workspace/tasks/{overdue.id}/").data
        self.assertEqual(detail["completion_percent"], 50)
        self.assertEqual(detail["deadline_status"], "overdue")
        self.assertEqual(detail["success_rating"], Task.RATING_LOW)

    def test_task_list_avoids_n_plus_1_and_cartesian_inflation(self):
        # Create 6 parent tasks each with 2 subtasks, 2 comments, and 2 time logs
        for idx in range(6):
            parent = Task.objects.create(
                organization=self.org,
                project=self.project,
                subgoal=self.subgoal,
                title=f"Parent {idx}",
                assignee=self.member_a,
                created_by=self.owner,
                status=Task.STATUS_IN_PROGRESS,
            )
            for s in range(2):
                Task.objects.create(
                    organization=self.org,
                    project=self.project,
                    subgoal=self.subgoal,
                    parent=parent,
                    title=f"Sub {idx}-{s}",
                    assignee=self.member_a,
                    created_by=self.owner,
                    status=Task.STATUS_DONE if s == 0 else Task.STATUS_TODO,
                )
                TaskComment.objects.create(task=parent, author=self.owner, content=f"C{s}")
                TimeLog.objects.create(
                    organization=self.org,
                    user=self.member_a,
                    task=parent,
                    hours=1.5,
                    date=timezone.localdate(),
                )

        self.client.force_authenticate(user=self.owner)
        # 1 query for TaskViewSet list (with Subquery annotations) — no N+1!
        with self.assertNumQueries(1):
            resp = self.client.get(f"/api/v1/workspace/tasks/?organization={self.org.id}")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        parents = [t for t in resp.data if t["title"].startswith("Parent ")]
        self.assertEqual(len(parents), 6)
        for p in parents:
            # Verify Subquery annotations avoid Cartesian-product multiplication
            self.assertEqual(p["logged_hours"], 3.0)
            self.assertEqual(p["comment_count"], 2)
            self.assertEqual(p["subtask_count"], 2)
            self.assertEqual(p["completed_subtask_count"], 1)
            self.assertEqual(p["completion_percent"], 50)

    def test_org_admin_who_is_not_goal_owner_cannot_create_task_for_others(self):
        other_admin = User.objects.create_user(
            email="otheradmin@example.com", password="Password123!", full_name="Other Admin", is_verified=True
        )
        Membership.objects.create(user=other_admin, organization=self.org, role=Membership.ROLE_ADMIN)
        GoalMember.objects.create(goal=self.goal, user=other_admin)

        self.client.force_authenticate(user=other_admin)
        resp = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "title": "Admin Override Attempt",
                "assignee": self.member_a.id,
                "duration_hours": 1,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_oversized_description_and_comment_rejected(self):
        self.client.force_authenticate(user=self.owner)
        bad_task = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "title": "Huge Desc",
                "description": "a" * 5001,
                "assignee": self.owner.id,
                "duration_hours": 1,
            },
            format="json",
        )
        self.assertEqual(bad_task.status_code, status.HTTP_400_BAD_REQUEST)

        t = Task.objects.create(
            organization=self.org,
            project=self.project,
            subgoal=self.subgoal,
            title="Normal",
            assignee=self.member_a,
            created_by=self.owner,
        )
        bad_comment = self.client.post(
            "/api/v1/workspace/task-comments/",
            {"task": t.id, "content": "b" * 4001},
            format="json",
        )
        self.assertEqual(bad_comment.status_code, status.HTTP_400_BAD_REQUEST)

    def test_negative_and_zero_duration_hours_rejected(self):
        # 1. Arrange: authenticate as the goal owner
        self.client.force_authenticate(user=self.owner)

        for bad_duration in (0, -5):
            # 2. Act: send invalid duration_hours to the tasks endpoint
            resp = self.client.post(
                "/api/v1/workspace/tasks/",
                {
                    "organization": self.org.id,
                    "project": self.project.id,
                    "subgoal": self.subgoal.id,
                    "title": "Invalid Duration Task",
                    "assignee": self.member_a.id,
                    "duration_hours": bad_duration,
                },
                format="json",
            )

            # 3. Assert: rejected with 400 on the right field, nothing saved
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn("duration_hours", resp.data)

        self.assertEqual(Task.objects.count(), 0)