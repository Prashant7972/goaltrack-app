from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.core.cache import cache
from django.test import TransactionTestCase
from rest_framework import status
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User
from config.asgi import application
from goals.models import Goal, GoalMember, SubGoal
from organizations.models import Membership, Organization
from projects.models import Project, Sprint
from tasks.models import Task


class ProjectAndSprintTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email="projowner@example.com", password="Password123!", full_name="Proj Owner", is_verified=True
        )
        self.org = Organization.objects.create(name="Proj Org", created_by=self.owner)
        Membership.objects.create(user=self.owner, organization=self.org, role=Membership.ROLE_ADMIN)
        self.project = Project.objects.create(organization=self.org, name="Core", key="CORE", lead=self.owner)
        self.client.force_authenticate(user=self.owner)

    def test_project_key_validation_and_duplicate_returns_400(self):
        bad_key = self.client.post(
            "/api/v1/workspace/projects/",
            {"organization": self.org.id, "name": "Bad Key", "key": "a"},
            format="json",
        )
        self.assertEqual(bad_key.status_code, status.HTTP_400_BAD_REQUEST)

        dup_key = self.client.post(
            "/api/v1/workspace/projects/",
            {"organization": self.org.id, "name": "Duplicate", "key": "core"},
            format="json",
        )
        self.assertEqual(dup_key.status_code, status.HTTP_400_BAD_REQUEST)

    def test_sprint_start_single_active_and_cannot_restart_completed(self):
        s1 = Sprint.objects.create(organization=self.org, project=self.project, name="Sprint 1")
        s2 = Sprint.objects.create(organization=self.org, project=self.project, name="Sprint 2")

        self.assertEqual(self.client.post(f"/api/v1/workspace/sprints/{s1.id}/start/").status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.client.post(f"/api/v1/workspace/sprints/{s2.id}/start/").status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(
            self.client.post(f"/api/v1/workspace/sprints/{s1.id}/complete/").status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            self.client.post(f"/api/v1/workspace/sprints/{s1.id}/start/").status_code, status.HTTP_400_BAD_REQUEST
        )

    def test_regular_member_cannot_create_edit_or_delete_project_or_sprint(self):
        member = User.objects.create_user(
            email="pmem@example.com", password="Password123!", full_name="Member", is_verified=True
        )
        Membership.objects.create(user=member, organization=self.org, role=Membership.ROLE_MEMBER)
        sprint = Sprint.objects.create(organization=self.org, project=self.project, name="S-Lock")

        self.client.force_authenticate(user=member)
        self.assertEqual(
            self.client.post(
                "/api/v1/workspace/projects/",
                {"organization": self.org.id, "name": "New", "key": "NEWP"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/workspace/projects/{self.project.id}/",
                {"name": "Renamed"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/workspace/projects/{self.project.id}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/workspace/sprints/{sprint.id}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(f"/api/v1/workspace/sprints/{sprint.id}/start/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_project_completeness_success_ratio_and_visibility_isolation(self):
        from datetime import timedelta
        from django.utils import timezone

        now = timezone.now()
        member_a = User.objects.create_user(
            email="pa@example.com", password="Password123!", full_name="Member A", is_verified=True
        )
        member_b = User.objects.create_user(
            email="pb@example.com", password="Password123!", full_name="Member B", is_verified=True
        )
        Membership.objects.create(user=member_a, organization=self.org, role=Membership.ROLE_MEMBER)
        Membership.objects.create(user=member_b, organization=self.org, role=Membership.ROLE_MEMBER)
        goal = Goal.objects.create(organization=self.org, project=self.project, title="G1", owner=self.owner)
        GoalMember.objects.create(goal=goal, user=self.owner)
        GoalMember.objects.create(goal=goal, user=member_a)
        subgoal = SubGoal.objects.create(organization=self.org, goal=goal, title="SG1", created_by=self.owner)

        # 1 Good (done on time), 1 Avg (done 1h late), 1 Low (open 3h overdue, 50% progress)
        Task.objects.create(
            organization=self.org, project=self.project, subgoal=subgoal, title="Good",
            status=Task.STATUS_DONE, assignee=member_a, created_by=self.owner, due_date=now + timedelta(hours=3),
        )
        Task.objects.create(
            organization=self.org, project=self.project, subgoal=subgoal, title="Avg",
            status=Task.STATUS_DONE, assignee=member_a, created_by=self.owner, due_date=now - timedelta(hours=1),
        )
        Task.objects.create(
            organization=self.org, project=self.project, subgoal=subgoal, title="Low",
            status=Task.STATUS_IN_PROGRESS, assignee=member_a, created_by=self.owner, due_date=now - timedelta(hours=3),
        )

        # Goal owner sees full roll-up: completeness (100+100+50)/3=83.3, ratio (100+50+0)/3=50.0
        owner_data = self.client.get(f"/api/v1/workspace/projects/{self.project.id}/").data
        self.assertEqual(owner_data["task_count"], 3)
        self.assertEqual(owner_data["completed_task_count"], 2)
        self.assertEqual(owner_data["completeness_percent"], 83.3)
        self.assertEqual(owner_data["success_ratio"], 50.0)
        self.assertEqual(owner_data["good_count"], 1)
        self.assertEqual(owner_data["avg_count"], 1)
        self.assertEqual(owner_data["low_count"], 1)

        # Member B has no visible tasks in this project
        self.client.force_authenticate(user=member_b)
        b_data = self.client.get(f"/api/v1/workspace/projects/{self.project.id}/").data
        self.assertEqual(b_data["task_count"], 0)
        self.assertEqual(b_data["completeness_percent"], 0.0)
        self.assertIsNone(b_data["success_ratio"])

    def test_project_list_avoids_n_plus_1(self):
        # 1. Arrange: create 5 more projects (6 total), each with a lead, goal, and active sprint
        for i in range(5):
            p = Project.objects.create(
                organization=self.org,
                name=f"Proj {i}",
                key=f"PRJ{i}",
                lead=self.owner,
            )
            Goal.objects.create(organization=self.org, project=p, title=f"G{i}", owner=self.owner)
            Sprint.objects.create(
                organization=self.org,
                project=p,
                name=f"S{i}",
                status=Sprint.STATUS_ACTIVE,
            )

        # 2. Act & Assert: 1 main query + 1 tasks prefetch + 1 sprints prefetch = 3 total
        with self.assertNumQueries(3):
            resp = self.client.get(f"/api/v1/workspace/projects/?organization={self.org.id}")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 6)

        proj0 = next(item for item in resp.data if item["key"] == "PRJ0")
        self.assertEqual(proj0["lead_name"], "Proj Owner")
        self.assertEqual(proj0["goal_count"], 1)
        self.assertEqual(proj0["active_sprint_name"], "S0")

    def test_sprint_list_avoids_n_plus_1(self):
        goal = Goal.objects.create(organization=self.org, project=self.project, title="G1", owner=self.owner)
        GoalMember.objects.create(goal=goal, user=self.owner)
        subgoal = SubGoal.objects.create(organization=self.org, goal=goal, title="SG1", created_by=self.owner)

        s_empty = Sprint.objects.create(organization=self.org, project=self.project, name="Empty Sprint")
        s_mixed = Sprint.objects.create(organization=self.org, project=self.project, name="Mixed Sprint")
        s_todo = Sprint.objects.create(organization=self.org, project=self.project, name="Todo Sprint")

        # Mixed sprint: done (5 pts) + done (None pts) + todo (3 pts) -> 3 tasks, 2 done, 8 pts
        Task.objects.create(
            organization=self.org, project=self.project, sprint=s_mixed, subgoal=subgoal,
            title="Done 5", status=Task.STATUS_DONE, story_points=5, assignee=self.owner, created_by=self.owner,
        )
        Task.objects.create(
            organization=self.org, project=self.project, sprint=s_mixed, subgoal=subgoal,
            title="Done None", status=Task.STATUS_DONE, story_points=None, assignee=self.owner, created_by=self.owner,
        )
        Task.objects.create(
            organization=self.org, project=self.project, sprint=s_mixed, subgoal=subgoal,
            title="Todo 3", status=Task.STATUS_TODO, story_points=3, assignee=self.owner, created_by=self.owner,
        )

        # Todo-only sprint: todo (2 pts) + todo (None pts) -> 2 tasks, 0 done, 2 pts
        Task.objects.create(
            organization=self.org, project=self.project, sprint=s_todo, subgoal=subgoal,
            title="Todo 2", status=Task.STATUS_TODO, story_points=2, assignee=self.owner, created_by=self.owner,
        )
        Task.objects.create(
            organization=self.org, project=self.project, sprint=s_todo, subgoal=subgoal,
            title="Todo None", status=Task.STATUS_TODO, story_points=None, assignee=self.owner, created_by=self.owner,
        )

        with self.assertNumQueries(1):
            resp = self.client.get(f"/api/v1/workspace/sprints/?organization={self.org.id}")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 3)

        by_id = {item["id"]: item for item in resp.data}

        self.assertEqual(by_id[s_empty.id]["task_count"], 0)
        self.assertEqual(by_id[s_empty.id]["completed_task_count"], 0)
        self.assertEqual(by_id[s_empty.id]["total_story_points"], 0)
        self.assertIsInstance(by_id[s_empty.id]["total_story_points"], int)

        self.assertEqual(by_id[s_mixed.id]["task_count"], 3)
        self.assertEqual(by_id[s_mixed.id]["completed_task_count"], 2)
        self.assertEqual(by_id[s_mixed.id]["total_story_points"], 8)

        self.assertEqual(by_id[s_todo.id]["task_count"], 2)
        self.assertEqual(by_id[s_todo.id]["completed_task_count"], 0)
        self.assertEqual(by_id[s_todo.id]["total_story_points"], 2)


class SprintBroadcastTests(TransactionTestCase):
    async def test_sprint_complete_rolls_unfinished_tasks_and_broadcasts_board_update(self):
        owner = await sync_to_async(User.objects.create_user)(
            email="wsproj@example.com", password="Password123!", full_name="WS Owner", is_verified=True
        )
        org = await sync_to_async(Organization.objects.create)(name="WS Proj Org", created_by=owner)
        await sync_to_async(Membership.objects.create)(user=owner, organization=org, role=Membership.ROLE_ADMIN)
        project = await sync_to_async(Project.objects.create)(
            organization=org, name="Core", key="CORE", lead=owner
        )
        goal = await sync_to_async(Goal.objects.create)(organization=org, project=project, title="G1", owner=owner)
        await sync_to_async(GoalMember.objects.create)(goal=goal, user=owner)
        subgoal = await sync_to_async(SubGoal.objects.create)(
            organization=org, goal=goal, title="SG1", created_by=owner
        )
        sprint = await sync_to_async(Sprint.objects.create)(
            organization=org, project=project, name="Sprint 1", status=Sprint.STATUS_ACTIVE
        )
        task_done = await sync_to_async(Task.objects.create)(
            organization=org,
            project=project,
            sprint=sprint,
            subgoal=subgoal,
            title="Done Task",
            status=Task.STATUS_DONE,
            assignee=owner,
            created_by=owner,
        )
        task_todo = await sync_to_async(Task.objects.create)(
            organization=org,
            project=project,
            sprint=sprint,
            subgoal=subgoal,
            title="Open Task",
            status=Task.STATUS_TODO,
            assignee=owner,
            created_by=owner,
        )

        token = str(AccessToken.for_user(owner))
        comm = WebsocketCommunicator(
            application,
            f"/ws/board/{org.id}/",
            headers=[(b"host", b"localhost"), (b"origin", b"http://localhost")],
        )
        connected, _ = await comm.connect()
        self.assertTrue(connected)
        await comm.send_json_to({"type": "auth", "token": token})
        self.assertEqual((await comm.receive_json_from())["type"], "auth_ok")

        def _complete_sprint():
            client = APIClient()
            client.force_authenticate(user=owner)
            return client.post(f"/api/v1/workspace/sprints/{sprint.id}/complete/")

        resp = await sync_to_async(_complete_sprint)()
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        event = await comm.receive_json_from()
        self.assertEqual(event["event"], "board_updated")
        await comm.disconnect()

        await sync_to_async(task_done.refresh_from_db)()
        await sync_to_async(task_todo.refresh_from_db)()
        self.assertEqual(task_done.sprint_id, sprint.id)
        self.assertIsNone(task_todo.sprint_id)
