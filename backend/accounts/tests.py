import re
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from accounts.models import User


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
        self.assertTrue(su.is_verified)

    def test_signup_whitespace_password_and_otp_hashing(self):
        bad_pw = self.client.post(
            "/api/v1/auth/signup/",
            {"full_name": "Alice Dev", "email": "alice@example.com", "password": "        "},
            format="json",
        )
        self.assertEqual(bad_pw.status_code, status.HTTP_400_BAD_REQUEST)

        resp = self.client.post(
            "/api/v1/auth/signup/",
            {"full_name": "Alice Dev", "email": "Alice@Example.COM", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        raw_otp = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)

        user = User.objects.get(email="alice@example.com")
        self.assertNotEqual(user.otp_code, raw_otp)

        # Unverified user cannot log in yet
        blocked_login = self.client.post(
            "/api/v1/auth/login/",
            {"email": "alice@example.com", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(blocked_login.status_code, status.HTTP_403_FORBIDDEN)

        # Verify OTP succeeds and returns JWT pair
        verify_resp = self.client.post(
            "/api/v1/auth/verify-otp/",
            {"email": "alice@example.com", "otp": raw_otp},
            format="json",
        )
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        self.assertIn("access", verify_resp.data["tokens"])

    def test_resend_otp_and_otp_expiry_after_10_minutes(self):
        user = User.objects.create_user(
            email="expiring@example.com", password="StrongPassword123!", full_name="Expiring", is_verified=False
        )
        raw_otp = user.generate_otp()
        user.otp_created_at = timezone.now() - timedelta(minutes=11)
        user.save(update_fields=["otp_created_at"])

        expired_resp = self.client.post(
            "/api/v1/auth/verify-otp/",
            {"email": "expiring@example.com", "otp": raw_otp},
            format="json",
        )
        self.assertEqual(expired_resp.status_code, status.HTTP_400_BAD_REQUEST)

        resend_resp = self.client.post(
            "/api/v1/auth/resend-otp/",
            {"email": "expiring@example.com"},
            format="json",
        )
        self.assertEqual(resend_resp.status_code, status.HTTP_200_OK)
        new_otp = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)

        verify_resp = self.client.post(
            "/api/v1/auth/verify-otp/",
            {"email": "expiring@example.com", "otp": new_otp},
            format="json",
        )
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)

    def test_reset_password_keeps_is_verified_false(self):
        unverified = User.objects.create_user(
            email="unverified@example.com", password="OldPassword123!", full_name="Unverified", is_verified=False
        )
        self.client.post("/api/v1/auth/forgot-password/", {"email": "unverified@example.com"}, format="json")
        reset_code = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        reset_resp = self.client.post(
            "/api/v1/auth/reset-password/",
            {"email": "unverified@example.com", "otp": reset_code, "new_password": "NewPassword456!"},
            format="json",
        )
        self.assertEqual(reset_resp.status_code, status.HTTP_200_OK)
        unverified.refresh_from_db()
        self.assertFalse(unverified.is_verified)
        self.assertTrue(unverified.check_password("NewPassword456!"))

    def test_token_refresh_rotation_and_logout_blacklist(self):
        User.objects.create_user(
            email="jwt@example.com", password="StrongPassword123!", full_name="JWT User", is_verified=True
        )
        login_resp = self.client.post(
            "/api/v1/auth/login/",
            {"email": "jwt@example.com", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        refresh_1 = login_resp.data["tokens"]["refresh"]

        rotated = self.client.post("/api/v1/auth/token/refresh/", {"refresh": refresh_1}, format="json")
        self.assertEqual(rotated.status_code, status.HTTP_200_OK)
        access_2 = rotated.data["access"]
        refresh_2 = rotated.data["refresh"]
        self.assertNotEqual(refresh_1, refresh_2)

        # Old rotated refresh token must now be rejected
        old_refresh = self.client.post("/api/v1/auth/token/refresh/", {"refresh": refresh_1}, format="json")
        self.assertEqual(old_refresh.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_2}")
        logout_resp = self.client.post("/api/v1/auth/logout/", {"refresh": refresh_2}, format="json")
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)

        after_logout = self.client.post("/api/v1/auth/token/refresh/", {"refresh": refresh_2}, format="json")
        self.assertEqual(after_logout.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_otp_lockout_and_smtp_failure_no_oracle(self):
        user = User.objects.create_user(
            email="lockout@example.com", password="StrongPassword123!", full_name="Lockout", is_verified=False
        )
        raw_otp = user.generate_otp()
        for _ in range(User.MAX_OTP_ATTEMPTS):
            self.assertFalse(user.verify_otp("000000"))
        user.refresh_from_db()
        self.assertIsNone(user.otp_code)
        self.assertFalse(user.verify_otp(raw_otp))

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

    def test_otp_endpoint_rate_throttle_returns_429(self):
        for _ in range(5):
            resp = self.client.post(
                "/api/v1/auth/forgot-password/",
                {"email": "nobody@example.com"},
                format="json",
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

        throttled = self.client.post(
            "/api/v1/auth/forgot-password/",
            {"email": "nobody@example.com"},
            format="json",
        )
        self.assertEqual(throttled.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_otp_purpose_isolation_and_reset_revokes_outstanding_tokens(self):
        user = User.objects.create_user(
            email="purpose@example.com", password="OldPassword123!", full_name="Purpose", is_verified=True
        )
        # Login issues an active refresh token
        login = self.client.post(
            "/api/v1/auth/login/",
            {"email": "purpose@example.com", "password": "OldPassword123!"},
            format="json",
        )
        old_refresh = login.data["tokens"]["refresh"]
        self.assertIn("refresh_token", login.cookies)
        self.assertTrue(login.cookies["refresh_token"]["httponly"])

        # verify_email OTP cannot be used for password reset
        verify_otp = user.generate_otp(purpose=User.OTP_PURPOSE_VERIFY)
        bad_reset = self.client.post(
            "/api/v1/auth/reset-password/",
            {"email": "purpose@example.com", "otp": verify_otp, "new_password": "NewPassword456!"},
            format="json",
        )
        self.assertEqual(bad_reset.status_code, status.HTTP_400_BAD_REQUEST)

        # reset_password OTP resets password and revokes the old refresh token
        reset_otp = user.generate_otp(purpose=User.OTP_PURPOSE_RESET)
        ok_reset = self.client.post(
            "/api/v1/auth/reset-password/",
            {"email": "purpose@example.com", "otp": reset_otp, "new_password": "NewPassword456!"},
            format="json",
        )
        self.assertEqual(ok_reset.status_code, status.HTTP_200_OK)

        stolen_refresh = self.client.post("/api/v1/auth/token/refresh/", {"refresh": old_refresh}, format="json")
        self.assertEqual(stolen_refresh.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_resend_otp_uniform_response_cookie_refresh_and_logout_ownership(self):
        verified = User.objects.create_user(
            email="ver@example.com", password="StrongPassword123!", full_name="Ver", is_verified=True
        )
        other = User.objects.create_user(
            email="other@example.com", password="StrongPassword123!", full_name="Other", is_verified=True
        )

        # ResendOTPView returns identical 200 for missing and already-verified emails
        missing_resp = self.client.post("/api/v1/auth/resend-otp/", {"email": "nope@example.com"}, format="json")
        verified_resp = self.client.post("/api/v1/auth/resend-otp/", {"email": "ver@example.com"}, format="json")
        self.assertEqual(missing_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(verified_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(missing_resp.data, verified_resp.data)

        # Cookie-based refresh returns only access token (keeps rotated refresh inside HttpOnly cookie)
        self.client.post(
            "/api/v1/auth/login/",
            {"email": "ver@example.com", "password": "StrongPassword123!"},
            format="json",
        )
        cookie_refresh = self.client.post("/api/v1/auth/token/refresh/", {}, format="json")
        self.assertEqual(cookie_refresh.status_code, status.HTTP_200_OK)
        self.assertIn("access", cookie_refresh.data)
        self.assertNotIn("refresh", cookie_refresh.data)
        ver_refresh = self.client.cookies["refresh_token"].value

        # Another user cannot blacklist ver's refresh token via LogoutView
        other_client = APIClient()
        other_login = other_client.post(
            "/api/v1/auth/login/",
            {"email": "other@example.com", "password": "StrongPassword123!"},
            format="json",
        )
        other_client.credentials(HTTP_AUTHORIZATION=f"Bearer {other_login.data['tokens']['access']}")
        hijack_logout = other_client.post("/api/v1/auth/logout/", {"refresh": ver_refresh}, format="json")
        self.assertEqual(hijack_logout.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(verified.is_verified)
        self.assertTrue(other.is_verified)

    def test_signup_does_not_overwrite_existing_unverified_account_and_refresh_non_dict_400(self):
        orig = User.objects.create_user(
            email="victim@example.com", password="OriginalPassword123!", full_name="Real Victim", is_verified=False
        )
        resp = self.client.post(
            "/api/v1/auth/signup/",
            {"email": "victim@example.com", "full_name": "Attacker Name", "password": "AttackerPassword123!"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        orig.refresh_from_db()
        self.assertEqual(orig.full_name, "Real Victim")
        self.assertTrue(orig.check_password("OriginalPassword123!"))
        self.assertFalse(orig.check_password("AttackerPassword123!"))

        non_dict = self.client.post("/api/v1/auth/token/refresh/", ["not", "a", "dict"], format="json")
        self.assertEqual(non_dict.status_code, status.HTTP_400_BAD_REQUEST)
