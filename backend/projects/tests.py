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
