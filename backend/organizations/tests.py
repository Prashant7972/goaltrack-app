from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from goals.models import Goal, GoalMember
from organizations.models import JoinRequest, Membership, Organization
from projects.models import Project


class OrganizationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="admin@example.com", password="Password123!", full_name="Org Admin", is_verified=True
        )
        self.member = User.objects.create_user(
            email="member@example.com", password="Password123!", full_name="Org Member", is_verified=True
        )
        self.outsider = User.objects.create_user(
            email="outsider@example.com", password="Password123!", full_name="Outsider", is_verified=True
        )
        self.org = Organization.objects.create(name="Alpha Workspace", created_by=self.admin)
        self.other_org = Organization.objects.create(name="Beta Workspace", created_by=self.admin)
        self.admin_mem = Membership.objects.create(user=self.admin, organization=self.org, role=Membership.ROLE_ADMIN)
        Membership.objects.create(user=self.admin, organization=self.other_org, role=Membership.ROLE_ADMIN)
        self.member_mem = Membership.objects.create(user=self.member, organization=self.org, role=Membership.ROLE_MEMBER)

    def test_portal_pagination_search_hides_invite_code(self):
        self.client.force_authenticate(user=self.outsider)
        portal = self.client.get("/api/v1/organizations/portal/?search=Alpha")
        self.assertEqual(portal.status_code, status.HTTP_200_OK)
        self.assertEqual(portal.data["count"], 1)
        row = portal.data["results"][0]
        self.assertEqual(row["owner_name"], "Org Admin")
        self.assertIsNone(row["created_by"])
        self.assertEqual(row["member_count"], 2)
        self.assertIsNone(row["invite_code"])
        self.assertEqual(row["membership_status"], "none")

        self.client.force_authenticate(user=self.admin)
        admin_portal = self.client.get("/api/v1/organizations/portal/?search=Alpha")
        self.assertEqual(admin_portal.data["results"][0]["invite_code"], self.org.invite_code)
        self.assertEqual(admin_portal.data["results"][0]["membership_status"], "member")

    def test_apply_reject_reapply_preserves_history_and_approve_creates_membership(self):
        self.client.force_authenticate(user=self.outsider)
        apply1 = self.client.post(f"/api/v1/organizations/{self.org.id}/apply/")
        self.assertEqual(apply1.status_code, status.HTTP_201_CREATED)
        jr1 = JoinRequest.objects.get(organization=self.org, user=self.outsider, status=JoinRequest.STATUS_PENDING)

        self.client.force_authenticate(user=self.admin)
        rej = self.client.post(f"/api/v1/organizations/{self.org.id}/requests/{jr1.id}/reject/")
        self.assertEqual(rej.status_code, status.HTTP_200_OK)

        self.client.force_authenticate(user=self.outsider)
        apply2 = self.client.post(f"/api/v1/organizations/{self.org.id}/apply/")
        self.assertEqual(apply2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(JoinRequest.objects.filter(organization=self.org, user=self.outsider).count(), 2)
        jr2 = JoinRequest.objects.get(organization=self.org, user=self.outsider, status=JoinRequest.STATUS_PENDING)

        self.client.force_authenticate(user=self.admin)
        approve = self.client.post(f"/api/v1/organizations/{self.org.id}/requests/{jr2.id}/approve/")
        self.assertEqual(approve.status_code, status.HTTP_200_OK)
        self.assertTrue(Membership.objects.filter(organization=self.org, user=self.outsider).exists())

    def test_join_with_invite_code_duplicate_rejected_and_throttled(self):
        self.client.force_authenticate(user=self.outsider)
        bad = self.client.post("/api/v1/organizations/join/", {"invite_code": "WRONG123"}, format="json")
        self.assertEqual(bad.status_code, status.HTTP_404_NOT_FOUND)

        ok = self.client.post("/api/v1/organizations/join/", {"invite_code": self.org.invite_code}, format="json")
        self.assertEqual(ok.status_code, status.HTTP_200_OK)

        dup = self.client.post("/api/v1/organizations/join/", {"invite_code": self.org.invite_code}, format="json")
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)

        # Remaining 7 allowed requests before 10/minute join throttle kicks in
        for _ in range(7):
            resp = self.client.post("/api/v1/organizations/join/", {"invite_code": "NOPE0000"}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        throttled = self.client.post("/api/v1/organizations/join/", {"invite_code": "NOPE0000"}, format="json")
        self.assertEqual(throttled.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_last_admin_guards_and_member_removal_cleans_goal_members(self):
        project = Project.objects.create(organization=self.org, name="Core", key="CORE", lead=self.admin)
        goal = Goal.objects.create(organization=self.org, project=project, title="Launch", owner=self.admin)
        GoalMember.objects.create(goal=goal, user=self.admin)
        GoalMember.objects.create(goal=goal, user=self.member)

        self.client.force_authenticate(user=self.admin)
        demote_last = self.client.patch(
            f"/api/v1/organizations/{self.org.id}/members/{self.admin_mem.id}/",
            {"role": Membership.ROLE_MEMBER},
            format="json",
        )
        self.assertEqual(demote_last.status_code, status.HTTP_400_BAD_REQUEST)

        remove_last = self.client.delete(
            f"/api/v1/organizations/{self.org.id}/members/{self.admin_mem.id}/remove/"
        )
        self.assertEqual(remove_last.status_code, status.HTTP_400_BAD_REQUEST)

        remove_member = self.client.delete(
            f"/api/v1/organizations/{self.org.id}/members/{self.member_mem.id}/remove/"
        )
        self.assertEqual(remove_member.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(GoalMember.objects.filter(goal=goal, user=self.member).exists())

    def test_cross_org_record_move_blocked(self):
        project = Project.objects.create(organization=self.org, name="Core", key="CORE", lead=self.admin)
        self.client.force_authenticate(user=self.admin)
        resp = self.client.patch(
            f"/api/v1/workspace/projects/{project.id}/",
            {"organization": self.other_org.id},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_secondary_admin_cannot_demote_or_remove_creator(self):
        Membership.objects.filter(pk=self.member_mem.pk).update(role=Membership.ROLE_ADMIN)
        self.client.force_authenticate(user=self.member)
        demote = self.client.patch(
            f"/api/v1/organizations/{self.org.id}/members/{self.admin_mem.id}/",
            {"role": Membership.ROLE_MEMBER},
            format="json",
        )
        self.assertEqual(demote.status_code, status.HTTP_403_FORBIDDEN)

        remove = self.client.delete(
            f"/api/v1/organizations/{self.org.id}/members/{self.admin_mem.id}/remove/"
        )
        self.assertEqual(remove.status_code, status.HTTP_403_FORBIDDEN)

    def test_portal_uses_prefetch_without_n_plus_1(self):
        for i in range(5):
            o = Organization.objects.create(name=f"Prefetch Org {i}", created_by=self.admin)
            Membership.objects.create(user=self.admin, organization=o, role=Membership.ROLE_ADMIN)
        self.client.force_authenticate(user=self.admin)
        # 1 count + 1 org page + 1 prefetch memberships + 1 prefetch join_requests
        with self.assertNumQueries(4):
            resp = self.client.get("/api/v1/organizations/portal/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["count"], 7)
