import re
from datetime import date
from unittest.mock import patch

from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.core import mail
from django.core.cache import cache
from django.test import TransactionTestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User
from chat.models import ChatGroup, Message
from config.asgi import application
from goals.models import Goal, GoalMember, SubGoal
from organizations.models import JoinRequest, Membership, Organization
from projects.models import Project, Sprint
from tasks.models import Task
from tracking.models import CalendarEvent, TimeLog


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AuthAndSecurityTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_health_check_and_api_versioning(self):
        resp = self.client.get("/api/health/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["status"], "ok")

    def test_create_superuser_rejects_false_flags_and_normalizes_email(self):
        with self.assertRaises(ValueError):
            User.objects.create_superuser("ADMIN@EXAMPLE.COM", "StrongPass123!", full_name="Admin", is_staff=False)
        with self.assertRaises(ValueError):
            User.objects.create_superuser("ADMIN@EXAMPLE.COM", "StrongPass123!", full_name="Admin", is_superuser=False)
        su = User.objects.create_superuser("AdminUser@Example.COM", "StrongPass123!", full_name="Super")
        self.assertEqual(su.email, "adminuser@example.com")

    def test_signup_otp_hashing_logout_and_reset_keeps_verification_gate(self):
        # Whitespace-only password rejected
        bad_pw = self.client.post(
            "/api/v1/auth/signup/",
            {"full_name": "Alice Dev", "email": "alice@example.com", "password": "        "},
            format="json",
        )
        self.assertEqual(bad_pw.status_code, status.HTTP_400_BAD_REQUEST)

        # Unverified account resets password: must NOT become is_verified=True
        unverified = User.objects.create_user(
            email="unverified@example.com", password="OldPassword123!", full_name="Unverified", is_verified=False
        )
        self.client.post("/api/v1/auth/forgot-password/", {"email": "unverified@example.com"}, format="json")
        reset_code = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        # OTP in DB must be hashed, not plaintext
        unverified.refresh_from_db()
        self.assertNotEqual(unverified.otp_code, reset_code)
        reset_resp = self.client.post(
            "/api/v1/auth/reset-password/",
            {"email": "unverified@example.com", "otp": reset_code, "new_password": "NewPassword456!"},
            format="json",
        )
        self.assertEqual(reset_resp.status_code, status.HTTP_200_OK)
        unverified.refresh_from_db()
        self.assertFalse(unverified.is_verified)

        # Full verified signup -> OTP -> login -> logout blacklist flow
        cache.clear()
        mail.outbox.clear()
        resp = self.client.post(
            "/api/v1/auth/signup/",
            {"full_name": "Alice Dev", "email": "Alice@Example.COM", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        otp = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)

        verify_resp = self.client.post(
            "/api/v1/auth/verify-otp/",
            {"email": "alice@example.com", "otp": otp},
            format="json",
        )
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)

        login_resp = self.client.post(
            "/api/v1/auth/login/",
            {"email": "alice@example.com", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        access = login_resp.data["tokens"]["access"]
        refresh = login_resp.data["tokens"]["refresh"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        logout_resp = self.client.post("/api/v1/auth/logout/", {"refresh": refresh}, format="json")
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)

        # Refresh token is now blacklisted
        refresh_again = self.client.post("/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(refresh_again.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_otp_lockout_and_smtp_failure_behavior(self):
        user = User.objects.create_user(
            email="lockout@example.com", password="StrongPassword123!", full_name="Lockout", is_verified=False
        )
        raw_otp = user.generate_otp()
        for _ in range(User.MAX_OTP_ATTEMPTS):
            self.assertFalse(user.verify_otp("000000"))
        user.refresh_from_db()
        # Even the real OTP is invalidated after max failed attempts
        self.assertIsNone(user.otp_code)
        self.assertFalse(user.verify_otp(raw_otp))

        # SMTP outage during Signup does NOT roll back user creation and does NOT leak exception text
        with patch("accounts.views.send_mail", side_effect=RuntimeError("internal smtp secret host 10.0.0.5")):
            with self.assertLogs("accounts.views", level="ERROR"):
                signup_fail = self.client.post(
                    "/api/v1/auth/signup/",
                    {"full_name": "Smtp User", "email": "smtpoutage@example.com", "password": "StrongPassword123!"},
                    format="json",
                )
            self.assertEqual(signup_fail.status_code, status.HTTP_502_BAD_GATEWAY)
            self.assertNotIn("10.0.0.5", signup_fail.data["detail"])
            self.assertTrue(User.objects.filter(email="smtpoutage@example.com").exists())

            # ForgotPasswordView returns identical 200 on SMTP failure (no account enumeration oracle)
            with self.assertLogs("accounts.views", level="ERROR"):
                forgot_existing = self.client.post(
                    "/api/v1/auth/forgot-password/",
                    {"email": "lockout@example.com"},
                    format="json",
                )
            forgot_missing = self.client.post(
                "/api/v1/auth/forgot-password/",
                {"email": "doesnotexist@example.com"},
                format="json",
            )
            self.assertEqual(forgot_existing.status_code, status.HTTP_200_OK)
            self.assertEqual(forgot_missing.status_code, status.HTTP_200_OK)
            self.assertEqual(forgot_existing.data, forgot_missing.data)


class OrganizationAndHierarchyTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email="goalowner@example.com", password="Password123!", full_name="Goal Owner", is_verified=True
        )
        self.member_a = User.objects.create_user(
            email="membera@example.com", password="Password123!", full_name="Member A", is_verified=True
        )
        self.member_b = User.objects.create_user(
            email="memberb@example.com", password="Password123!", full_name="Member B", is_verified=True
        )
        self.non_goal_org_member = User.objects.create_user(
            email="orgonly@example.com", password="Password123!", full_name="Org Only", is_verified=True
        )
        self.viewer = User.objects.create_user(
            email="viewer@example.com", password="Password123!", full_name="Viewer User", is_verified=True
        )
        self.outsider = User.objects.create_user(
            email="outsider@example.com", password="Password123!", full_name="Outsider", is_verified=True
        )

        self.org = Organization.objects.create(name="Hierarchy Org", created_by=self.owner)
        self.other_org = Organization.objects.create(name="Second Org", created_by=self.owner)
        Membership.objects.create(user=self.owner, organization=self.org, role=Membership.ROLE_ADMIN)
        Membership.objects.create(user=self.owner, organization=self.other_org, role=Membership.ROLE_ADMIN)
        self.mem_a_membership = Membership.objects.create(
            user=self.member_a, organization=self.org, role=Membership.ROLE_MEMBER
        )
        Membership.objects.create(user=self.member_b, organization=self.org, role=Membership.ROLE_MEMBER)
        Membership.objects.create(user=self.non_goal_org_member, organization=self.org, role=Membership.ROLE_MEMBER)
        Membership.objects.create(user=self.viewer, organization=self.org, role=Membership.ROLE_VIEWER)

        self.project = Project.objects.create(
            organization=self.org, name="Core Platform", key="CORE", lead=self.owner
        )
        self.goal = Goal.objects.create(
            organization=self.org, project=self.project, title="Launch v1", owner=self.owner
        )
        GoalMember.objects.create(goal=self.goal, user=self.owner)
        GoalMember.objects.create(goal=self.goal, user=self.member_a)
        GoalMember.objects.create(goal=self.goal, user=self.member_b)

        self.subgoal = SubGoal.objects.create(
            organization=self.org, goal=self.goal, title="API Layer", created_by=self.owner
        )

    def test_portal_pagination_hides_invite_code_and_join_request_history(self):
        self.client.force_authenticate(user=self.outsider)
        portal = self.client.get("/api/v1/organizations/portal/?search=Hierarchy")
        self.assertEqual(portal.status_code, status.HTTP_200_OK)
        self.assertEqual(portal.data["count"], 1)
        row = portal.data["results"][0]
        self.assertEqual(row["owner_name"], "Goal Owner")
        self.assertEqual(row["member_count"], 5)
        self.assertIsNone(row["invite_code"])
        self.assertEqual(row["membership_status"], "none")

        # Apply -> Reject -> Re-apply preserves historical rejected row
        apply1 = self.client.post(f"/api/v1/organizations/{self.org.id}/apply/")
        self.assertEqual(apply1.status_code, status.HTTP_201_CREATED)
        jr1 = JoinRequest.objects.get(organization=self.org, user=self.outsider, status=JoinRequest.STATUS_PENDING)

        self.client.force_authenticate(user=self.owner)
        rej = self.client.post(f"/api/v1/organizations/{self.org.id}/requests/{jr1.id}/reject/")
        self.assertEqual(rej.status_code, status.HTTP_200_OK)

        self.client.force_authenticate(user=self.outsider)
        apply2 = self.client.post(f"/api/v1/organizations/{self.org.id}/apply/")
        self.assertEqual(apply2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(JoinRequest.objects.filter(organization=self.org, user=self.outsider).count(), 2)

    def test_goal_member_max_10_and_org_removal_cleans_goal_member(self):
        self.client.force_authenticate(user=self.owner)
        for idx in range(4, 11):
            extra = User.objects.create_user(
                email=f"extra{idx}@example.com", password="Password123!", full_name=f"Extra {idx}", is_verified=True
            )
            Membership.objects.create(user=extra, organization=self.org, role=Membership.ROLE_MEMBER)
            resp = self.client.post(
                f"/api/v1/workspace/goals/{self.goal.id}/add_member/",
                {"user_id": extra.id},
                format="json",
            )
            self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        eleventh = User.objects.create_user(
            email="extra11@example.com", password="Password123!", full_name="Extra 11", is_verified=True
        )
        Membership.objects.create(user=eleventh, organization=self.org, role=Membership.ROLE_MEMBER)
        fail_resp = self.client.post(
            f"/api/v1/workspace/goals/{self.goal.id}/add_member/",
            {"user_id": eleventh.id},
            format="json",
        )
        self.assertEqual(fail_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Removing member_a from organization removes their GoalMember slot cleanly
        del_resp = self.client.delete(
            f"/api/v1/organizations/{self.org.id}/members/{self.mem_a_membership.id}/remove/"
        )
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(GoalMember.objects.filter(goal=self.goal, user=self.member_a).exists())

    def test_goal_subgoal_event_and_task_permissions_and_privacy(self):
        # Regular org member cannot edit or delete someone else's Goal
        self.client.force_authenticate(user=self.member_a)
        goal_edit = self.client.patch(
            f"/api/v1/workspace/goals/{self.goal.id}/",
            {"title": "Hijacked Goal"},
            format="json",
        )
        self.assertEqual(goal_edit.status_code, status.HTTP_403_FORBIDDEN)

        # Non-goal org member cannot create SubGoals under a Goal they aren't a member of
        self.client.force_authenticate(user=self.non_goal_org_member)
        sg_create = self.client.post(
            "/api/v1/workspace/subgoals/",
            {"organization": self.org.id, "goal": self.goal.id, "title": "Unauthorized SubGoal"},
            format="json",
        )
        self.assertEqual(sg_create.status_code, status.HTTP_403_FORBIDDEN)

        # Owner cannot move a Project between organizations
        self.client.force_authenticate(user=self.owner)
        cross_org = self.client.patch(
            f"/api/v1/workspace/projects/{self.project.id}/",
            {"organization": self.other_org.id},
            format="json",
        )
        self.assertEqual(cross_org.status_code, status.HTTP_403_FORBIDDEN)

        # Duplicate project key returns 400 (not 500)
        dup_proj = self.client.post(
            "/api/v1/workspace/projects/",
            {"organization": self.org.id, "name": "Duplicate", "key": "CORE"},
            format="json",
        )
        self.assertEqual(dup_proj.status_code, status.HTTP_400_BAD_REQUEST)

        # Goal owner creates task for Member A; Member A creates task for self
        t_owner = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "title": "Secret Member A Work",
                "assignee": self.member_a.id,
                "duration_hours": 4,
                "story_points": 5,
            },
            format="json",
        )
        self.assertEqual(t_owner.status_code, status.HTTP_201_CREATED)
        task_a_id = t_owner.data["id"]

        TimeLog.objects.create(
            organization=self.org,
            user=self.member_a,
            goal=self.goal,
            task_id=task_a_id,
            hours=2,
            date=date.today(),
        )
        ev = CalendarEvent.objects.create(
            organization=self.org, created_by=self.member_a, title="A Event", event_date=date.today()
        )

        # Member B (same Goal) cannot see Task A, cannot log time to Task A, cannot link Task A as parent, cannot edit Member A's event
        self.client.force_authenticate(user=self.member_b)
        self.assertEqual(len(self.client.get(f"/api/v1/workspace/tasks/?organization={self.org.id}").data), 0)
        self.assertEqual(len(self.client.get(f"/api/v1/workspace/timelogs/?organization={self.org.id}").data), 0)

        analytics_b = self.client.get(f"/api/v1/workspace/analytics/?organization={self.org.id}")
        self.assertEqual(analytics_b.status_code, status.HTTP_200_OK)
        self.assertEqual(analytics_b.data["total_tasks"], 0)
        self.assertEqual(analytics_b.data["total_logged_hours"], 0.0)

        probe_timelog = self.client.post(
            "/api/v1/workspace/timelogs/",
            {"organization": self.org.id, "task": task_a_id, "hours": 1, "date": date.today().isoformat()},
            format="json",
        )
        self.assertEqual(probe_timelog.status_code, status.HTTP_400_BAD_REQUEST)

        probe_parent = self.client.post(
            "/api/v1/workspace/tasks/",
            {
                "organization": self.org.id,
                "project": self.project.id,
                "subgoal": self.subgoal.id,
                "parent": task_a_id,
                "title": "Probe",
                "assignee": self.member_b.id,
                "duration_hours": 1,
            },
            format="json",
        )
        self.assertEqual(probe_parent.status_code, status.HTTP_400_BAD_REQUEST)

        edit_ev = self.client.delete(f"/api/v1/workspace/events/{ev.id}/")
        self.assertEqual(edit_ev.status_code, status.HTTP_403_FORBIDDEN)

        # Analytics for owner sees Task A & TimeLog
        self.client.force_authenticate(user=self.owner)
        analytics_owner = self.client.get(f"/api/v1/workspace/analytics/?organization={self.org.id}")
        self.assertEqual(analytics_owner.data["total_tasks"], 1)
        self.assertEqual(analytics_owner.data["total_logged_hours"], 2.0)

    def test_sprint_lifecycle_and_viewer_readonly(self):
        self.client.force_authenticate(user=self.viewer)
        self.assertEqual(
            self.client.post(
                "/api/v1/workspace/goals/",
                {"organization": self.org.id, "project": self.project.id, "title": "Viewer Goal"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.client.force_authenticate(user=self.owner)
        sprint = Sprint.objects.create(organization=self.org, project=self.project, name="Sprint 1")
        start_resp = self.client.post(f"/api/v1/workspace/sprints/{sprint.id}/start/")
        self.assertEqual(start_resp.status_code, status.HTTP_200_OK)

        task_todo = Task.objects.create(
            organization=self.org,
            project=self.project,
            sprint=sprint,
            subgoal=self.subgoal,
            title="Open Task",
            status=Task.STATUS_TODO,
            assignee=self.member_a,
            created_by=self.owner,
        )
        complete_resp = self.client.post(f"/api/v1/workspace/sprints/{sprint.id}/complete/")
        self.assertEqual(complete_resp.status_code, status.HTTP_200_OK)
        task_todo.refresh_from_db()
        self.assertIsNone(task_todo.sprint_id)


class WebSocketTests(TransactionTestCase):
    async def test_first_message_auth_origin_check_and_live_membership_removal(self):
        user = await sync_to_async(User.objects.create_user)(
            email="wsuser@example.com",
            password="Password123!",
            full_name="WS User",
            is_verified=True,
        )
        org = await sync_to_async(Organization.objects.create)(name="WS Org", created_by=user)
        membership = await sync_to_async(Membership.objects.create)(
            user=user, organization=org, role=Membership.ROLE_ADMIN
        )
        group = await sync_to_async(ChatGroup.objects.create)(organization=org, name="General", created_by=user)
        token = str(AccessToken.for_user(user))
        origin_headers = [(b"host", b"localhost"), (b"origin", b"http://localhost")]

        # Invalid origin is rejected by AllowedHostsOriginValidator
        bad_origin_comm = WebsocketCommunicator(
            application,
            f"/ws/chat/{org.id}/?group={group.id}",
            headers=[(b"host", b"localhost"), (b"origin", b"https://evil.example.com")],
        )
        bad_connected, _ = await bad_origin_comm.connect()
        self.assertFalse(bad_connected)

        # Valid origin authenticates via first message (no token in query string)
        chat_comm = WebsocketCommunicator(
            application,
            f"/ws/chat/{org.id}/?group={group.id}",
            headers=origin_headers,
        )
        connected, _ = await chat_comm.connect()
        self.assertTrue(connected)
        await chat_comm.send_json_to({"type": "auth", "token": token})
        auth_ok = await chat_comm.receive_json_from()
        self.assertEqual(auth_ok["type"], "auth_ok")

        await chat_comm.send_json_to({"content": "Hello Secure WS"})
        msg = await chat_comm.receive_json_from()
        self.assertEqual(msg["content"], "Hello Secure WS")

        # Over-long message rejected without closing socket
        await chat_comm.send_json_to({"content": "x" * (Message.MAX_CONTENT_LENGTH + 1)})
        err = await chat_comm.receive_json_from()
        self.assertIn("error", err)

        # Removed membership disconnects cleanly on next send
        await sync_to_async(membership.delete)()
        await chat_comm.send_json_to({"content": "Still there?"})
        close_msg = await chat_comm.receive_output()
        self.assertEqual(close_msg["type"], "websocket.close")
        await chat_comm.disconnect()

        # Board socket first-message auth
        await sync_to_async(Membership.objects.create)(user=user, organization=org, role=Membership.ROLE_ADMIN)
        board_comm = WebsocketCommunicator(application, f"/ws/board/{org.id}/", headers=origin_headers)
        board_connected, _ = await board_comm.connect()
        self.assertTrue(board_connected)
        await board_comm.send_json_to({"type": "auth", "token": token})
        self.assertEqual((await board_comm.receive_json_from())["type"], "auth_ok")
        await board_comm.disconnect()
