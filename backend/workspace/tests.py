from channels.testing import WebsocketCommunicator
from django.core import mail
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User
from config.asgi import application
from organizations.models import JoinRequest, Membership, Organization
from workspace.models import ChatGroup, Goal, Message, Task


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AuditSecurityAndFlowTests(APITestCase):
    def test_case_insensitive_signup_otp_and_login(self):
        res = self.client.post(
            "/api/auth/signup/",
            {"email": "TestUser@Example.COM", "full_name": "Test User", "password": "GoalTrack!2026"},
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(mail.outbox), 1)

        user = User.objects.get(email="testuser@example.com")
        res = self.client.post(
            "/api/auth/verify-otp/",
            {"email": "  testuser@example.com ", "otp": f" {user.otp_code} "},
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("access", res.data["tokens"])

        login_res = self.client.post(
            "/api/auth/login/",
            {"email": "TESTUSER@example.com", "password": "GoalTrack!2026"},
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)

    def test_unverified_resignup_resends_otp(self):
        self.client.post(
            "/api/auth/signup/",
            {"email": "new@example.com", "full_name": "First", "password": "GoalTrack!2026"},
        )
        res = self.client.post(
            "/api/auth/signup/",
            {"email": "new@example.com", "full_name": "Updated", "password": "GoalTrack!2026"},
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(User.objects.filter(email="new@example.com").count(), 1)
        self.assertEqual(User.objects.get(email="new@example.com").full_name, "Updated")

    def test_rbac_viewer_cannot_mutate_and_cross_org_rejected(self):
        admin = User.objects.create_user(email="admin@example.com", full_name="Admin", password="GoalTrack!2026", is_verified=True)
        viewer = User.objects.create_user(email="viewer@example.com", full_name="Viewer", password="GoalTrack!2026", is_verified=True)

        org_a = Organization.objects.create(name="Org A", created_by=admin)
        org_b = Organization.objects.create(name="Org B", created_by=admin)
        Membership.objects.create(organization=org_a, user=admin, role=Membership.ROLE_ADMIN)
        Membership.objects.create(organization=org_a, user=viewer, role=Membership.ROLE_VIEWER)
        Membership.objects.create(organization=org_b, user=admin, role=Membership.ROLE_ADMIN)

        goal_b = Goal.objects.create(organization=org_b, owner=admin, title="Org B Goal")

        self.client.force_authenticate(user=viewer)
        res = self.client.post("/api/workspace/goals/", {"organization": org_a.id, "title": "Hack"})
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        res = self.client.patch(f"/api/organizations/{org_a.id}/", {"name": "Renamed"})
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=admin)
        res = self.client.post(
            "/api/workspace/tasks/",
            {"organization": org_a.id, "goal": goal_b.id, "title": "Cross-org task"},
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_message_ownership_enforced(self):
        admin = User.objects.create_user(email="a@example.com", full_name="A", password="GoalTrack!2026", is_verified=True)
        member = User.objects.create_user(email="m@example.com", full_name="M", password="GoalTrack!2026", is_verified=True)
        org = Organization.objects.create(name="Org", created_by=admin)
        Membership.objects.create(organization=org, user=admin, role=Membership.ROLE_ADMIN)
        Membership.objects.create(organization=org, user=member, role=Membership.ROLE_MEMBER)

        msg = Message.objects.create(organization=org, sender=admin, content="Admin msg")
        self.client.force_authenticate(user=member)
        res = self.client.delete(f"/api/workspace/messages/{msg.id}/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_portal_hides_invite_code_from_non_members_and_join_clears_pending(self):
        owner = User.objects.create_user(email="o@example.com", full_name="O", password="GoalTrack!2026", is_verified=True)
        outsider = User.objects.create_user(email="x@example.com", full_name="X", password="GoalTrack!2026", is_verified=True)
        org = Organization.objects.create(name="Secret Org", created_by=owner)
        Membership.objects.create(organization=org, user=owner, role=Membership.ROLE_ADMIN)

        self.client.force_authenticate(user=outsider)
        portal_res = self.client.get("/api/organizations/portal/")
        self.assertEqual(portal_res.status_code, status.HTTP_200_OK)
        self.assertIsNone(portal_res.data[0]["invite_code"])
        self.assertEqual(portal_res.data[0]["membership_status"], "none")

        apply_res = self.client.post(f"/api/organizations/{org.id}/apply/")
        self.assertEqual(apply_res.status_code, status.HTTP_201_CREATED)

        # Joining with invite code clears pending request
        join_res = self.client.post("/api/organizations/join/", {"invite_code": org.invite_code})
        self.assertEqual(join_res.status_code, status.HTTP_200_OK)
        self.assertEqual(JoinRequest.objects.get(organization=org, user=outsider).status, JoinRequest.STATUS_APPROVED)

    def test_invalid_query_params_return_400_and_goal_task_analytics(self):
        user = User.objects.create_user(email="u@example.com", full_name="U", password="GoalTrack!2026", is_verified=True)
        org = Organization.objects.create(name="Org", created_by=user)
        Membership.objects.create(organization=org, user=user, role=Membership.ROLE_ADMIN)
        goal = Goal.objects.create(organization=org, owner=user, title="Launch")
        Task.objects.create(organization=org, goal=goal, created_by=user, title="T1", duration_hours=2.5, status="done")

        self.client.force_authenticate(user=user)
        bad_res = self.client.get("/api/workspace/analytics/?organization=abc")
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

        goals_res = self.client.get(f"/api/workspace/goals/?organization={org.id}")
        self.assertEqual(goals_res.status_code, status.HTTP_200_OK)
        self.assertEqual(goals_res.data[0]["task_count"], 1)
        self.assertEqual(goals_res.data[0]["completed_task_count"], 1)
        self.assertEqual(goals_res.data[0]["total_duration_hours"], 2.5)

    async def test_websocket_org_isolation(self):
        from asgiref.sync import sync_to_async

        u1 = await sync_to_async(User.objects.create_user)(
            email="ws1@example.com", full_name="WS1", password="GoalTrack!2026", is_verified=True
        )
        u2 = await sync_to_async(User.objects.create_user)(
            email="ws2@example.com", full_name="WS2", password="GoalTrack!2026", is_verified=True
        )
        org1 = await sync_to_async(Organization.objects.create)(name="WS Org 1", created_by=u1)
        org2 = await sync_to_async(Organization.objects.create)(name="WS Org 2", created_by=u2)
        await sync_to_async(Membership.objects.create)(organization=org1, user=u1, role=Membership.ROLE_MEMBER)
        await sync_to_async(Membership.objects.create)(organization=org2, user=u2, role=Membership.ROLE_MEMBER)
        grp1 = await sync_to_async(ChatGroup.objects.create)(organization=org1, name="dev", created_by=u1)

        tok1 = str(AccessToken.for_user(u1))
        tok2 = str(AccessToken.for_user(u2))

        # Outsider u2 cannot connect to org1's WebSocket
        comm_outsider = WebsocketCommunicator(application, f"/ws/chat/{org1.id}/?token={tok2}&group={grp1.id}")
        connected, _ = await comm_outsider.connect()
        self.assertFalse(connected)

        # Member u1 connects and sends a message in org1's group
        comm_member = WebsocketCommunicator(application, f"/ws/chat/{org1.id}/?token={tok1}&group={grp1.id}")
        connected, _ = await comm_member.connect()
        self.assertTrue(connected)
        await comm_member.send_json_to({"content": "Hello Org 1"})
        response = await comm_member.receive_json_from()
        self.assertEqual(response["content"], "Hello Org 1")
        self.assertEqual(response["group"], grp1.id)
        await comm_member.disconnect()

    def test_jira_subtasks_comments_and_in_review_status(self):
        user = User.objects.create_user(email="dev@example.com", full_name="Dev", password="GoalTrack!2026", is_verified=True)
        viewer = User.objects.create_user(email="view@example.com", full_name="View", password="GoalTrack!2026", is_verified=True)
        org = Organization.objects.create(name="Eng", created_by=user)
        Membership.objects.create(organization=org, user=user, role=Membership.ROLE_MEMBER)
        Membership.objects.create(organization=org, user=viewer, role=Membership.ROLE_VIEWER)

        self.client.force_authenticate(user=user)
        story = self.client.post(
            "/api/workspace/tasks/",
            {"organization": org.id, "title": "Auth flow", "issue_type": "story", "story_points": 5, "duration_hours": "4.0"},
        )
        self.assertEqual(story.status_code, status.HTTP_201_CREATED)
        story_id = story.data["id"]

        sub = self.client.post(
            "/api/workspace/tasks/",
            {"organization": org.id, "parent": story_id, "title": "Write tests", "issue_type": "subtask", "status": "done"},
        )
        self.assertEqual(sub.status_code, status.HTTP_201_CREATED)

        # Move story to in_review and add comment
        patch_res = self.client.patch(f"/api/workspace/tasks/{story_id}/", {"status": "in_review"})
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data["subtask_count"], 1)
        self.assertEqual(patch_res.data["completed_subtask_count"], 1)

        comment_res = self.client.post("/api/workspace/task-comments/", {"task": story_id, "content": "Ready for QA"})
        self.assertEqual(comment_res.status_code, status.HTTP_201_CREATED)

        # Viewer cannot post comment
        self.client.force_authenticate(user=viewer)
        denied = self.client.post("/api/workspace/task-comments/", {"task": story_id, "content": "Nope"})
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

    def test_projects_issue_keys_and_sprint_lifecycle(self):
        user = User.objects.create_user(email="pm@example.com", full_name="PM", password="GoalTrack!2026", is_verified=True)
        org = Organization.objects.create(name="Product Org", created_by=user)
        Membership.objects.create(organization=org, user=user, role=Membership.ROLE_ADMIN)
        self.client.force_authenticate(user=user)

        proj_res = self.client.post(
            "/api/workspace/projects/",
            {"organization": org.id, "name": "GoalTrack Core", "key": "gt"},
        )
        self.assertEqual(proj_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(proj_res.data["key"], "GT")
        proj_id = proj_res.data["id"]

        s1 = self.client.post(
            "/api/workspace/sprints/",
            {"organization": org.id, "project": proj_id, "name": "Sprint 1"},
        )
        s2 = self.client.post(
            "/api/workspace/sprints/",
            {"organization": org.id, "project": proj_id, "name": "Sprint 2"},
        )
        self.assertEqual(s1.status_code, status.HTTP_201_CREATED)
        s1_id, s2_id = s1.data["id"], s2.data["id"]

        # Create tasks in project -> auto-incrementing GT-1, GT-2
        t1 = self.client.post(
            "/api/workspace/tasks/",
            {"organization": org.id, "project": proj_id, "sprint": s1_id, "title": "Setup CI", "status": "done"},
        )
        t2 = self.client.post(
            "/api/workspace/tasks/",
            {"organization": org.id, "project": proj_id, "sprint": s1_id, "title": "Add OAuth", "status": "in_progress"},
        )
        self.assertEqual(t1.data["issue_key"], "GT-1")
        self.assertEqual(t2.data["issue_key"], "GT-2")

        # Start Sprint 1; starting Sprint 2 while Sprint 1 is active fails
        self.assertEqual(self.client.post(f"/api/workspace/sprints/{s1_id}/start/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post(f"/api/workspace/sprints/{s2_id}/start/").status_code, status.HTTP_400_BAD_REQUEST)

        # Complete Sprint 1 -> unfinished task t2 rolls back to backlog (sprint=None)
        comp_res = self.client.post(f"/api/workspace/sprints/{s1_id}/complete/")
        self.assertEqual(comp_res.status_code, status.HTTP_200_OK)
        self.assertEqual(Task.objects.get(id=t1.data["id"]).sprint_id, s1_id)
        self.assertIsNone(Task.objects.get(id=t2.data["id"]).sprint_id)

    def test_weak_password_rejected_on_signup(self):
        res = self.client.post(
            "/api/auth/signup/",
            {"email": "weak@example.com", "full_name": "Weak", "password": "password"},
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", res.data)

    def test_task_activity_labels_and_agile_analytics(self):
        user = User.objects.create_user(email="lead@example.com", full_name="Lead", password="GoalTrack!2026", is_verified=True)
        org = Organization.objects.create(name="Agile Org", created_by=user)
        Membership.objects.create(organization=org, user=user, role=Membership.ROLE_ADMIN)
        self.client.force_authenticate(user=user)

        proj = self.client.post("/api/workspace/projects/", {"organization": org.id, "name": "Core", "key": "CORE"}).data
        sprint = self.client.post("/api/workspace/sprints/", {"organization": org.id, "project": proj["id"], "name": "S1"}).data

        t = self.client.post(
            "/api/workspace/tasks/",
            {
                "organization": org.id,
                "project": proj["id"],
                "sprint": sprint["id"],
                "assignee": user.id,
                "title": "Build charts",
                "story_points": 8,
                "labels": "frontend, analytics",
            },
        )
        self.assertEqual(t.status_code, status.HTTP_201_CREATED)
        tid = t.data["id"]

        self.client.patch(f"/api/workspace/tasks/{tid}/", {"status": "done"})
        self.client.post(f"/api/workspace/sprints/{sprint['id']}/complete/")

        acts = self.client.get(f"/api/workspace/task-activities/?task={tid}")
        self.assertEqual(acts.status_code, status.HTTP_200_OK)
        self.assertTrue(any("status" in a["description"] for a in acts.data))

        analytics = self.client.get(f"/api/workspace/analytics/?organization={org.id}").data
        self.assertEqual(analytics["sprint_velocity"][0]["completed_points"], 8)
        self.assertEqual(analytics["assignee_workload"][0]["done_tasks"], 1)

    async def test_websocket_board_sync(self):
        from asgiref.sync import sync_to_async

        u = await sync_to_async(User.objects.create_user)(
            email="board@example.com", full_name="Board", password="GoalTrack!2026", is_verified=True
        )
        org = await sync_to_async(Organization.objects.create)(name="Board Org", created_by=u)
        await sync_to_async(Membership.objects.create)(organization=org, user=u, role=Membership.ROLE_MEMBER)
        tok = str(AccessToken.for_user(u))

        comm = WebsocketCommunicator(application, f"/ws/board/{org.id}/?token={tok}")
        connected, _ = await comm.connect()
        self.assertTrue(connected)
        await comm.disconnect()
