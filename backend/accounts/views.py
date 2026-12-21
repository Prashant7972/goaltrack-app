import logging
import secrets
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import (
    LoginSerializer,
    LogoutSerializer,
    ResendOTPSerializer,
    ResetPasswordSerializer,
    SignupSerializer,
    UserSerializer,
    VerifyOTPSerializer,
)

User = get_user_model()
logger = logging.getLogger(__name__)
REFRESH_COOKIE_NAME = "refresh_token"
REFRESH_COOKIE_PATH = "/api/v1/auth/"
_DUMMY_PASSWORD_HASH = make_password(secrets.token_urlsafe(16))


def _deliver_otp_email(user, raw_otp, subject="Your GoalTrack Verification OTP"):
    send_mail(
        subject=subject,
        message=f"Hello {user.full_name},\n\nYour verification OTP is: {raw_otp}\nIt expires in 10 minutes.",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def _set_refresh_cookie(response, refresh_token):
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        samesite="Lax",
        secure=not settings.DEBUG,
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response):
    response.delete_cookie(REFRESH_COOKIE_NAME, path=REFRESH_COOKIE_PATH)


def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


def _revoke_all_user_tokens(user):
    for outstanding in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=outstanding)


class SignupView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        full_name = serializer.validated_data["full_name"]
        password = serializer.validated_data["password"]

        raw_otp = None
        user = None
        try:
            with transaction.atomic():
                existing = User.objects.select_for_update().filter(email__iexact=email).first()
                if existing and existing.is_verified:
                    return Response(
                        {"email": ["An account with this email already exists."]},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if existing:
                    # Do not overwrite an existing unverified account's password/name (prevents pre-account takeover).
                    user = existing
                    if not existing.is_otp_cooldown_active(purpose=User.OTP_PURPOSE_VERIFY):
                        raw_otp = existing.generate_otp(purpose=User.OTP_PURPOSE_VERIFY)
                else:
                    user = User.objects.create_user(email=email, full_name=full_name, password=password)
                    raw_otp = user.generate_otp(purpose=User.OTP_PURPOSE_VERIFY)
        except DjangoValidationError as exc:
            return Response({"password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        except IntegrityError:
            return Response(
                {"email": ["An account with this email already exists."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if raw_otp:
            try:
                _deliver_otp_email(user, raw_otp)
            except Exception:
                logger.exception("SMTP delivery failure on signup for user_id=%s", user.id)
                return Response(
                    {"detail": "Account created, but verification email failed to send. Please use Resend OTP."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )

        return Response(
            {
                "message": "Signup successful. Please check your email for the 6-digit OTP.",
                "email": user.email,
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyOTPView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        serializer = VerifyOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        otp = serializer.validated_data["otp"]

        with transaction.atomic():
            user = User.objects.select_for_update().filter(email__iexact=email).first()
            if not user or user.is_verified or not user.verify_otp(otp, expected_purpose=User.OTP_PURPOSE_VERIFY):
                return Response({"detail": "Invalid or expired OTP."}, status=status.HTTP_400_BAD_REQUEST)

            user.is_verified = True
            user.clear_otp()
            user.save(update_fields=["is_verified", "otp_code", "otp_purpose", "otp_created_at", "otp_failed_attempts"])

        tokens = get_tokens_for_user(user)
        response = Response(
            {
                "message": "Email verified successfully.",
                "tokens": tokens,
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )
        _set_refresh_cookie(response, tokens["refresh"])
        return response


class ResendOTPView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        serializer = ResendOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        user = User.objects.filter(email__iexact=email, is_active=True, is_verified=False).first()
        if user and not user.is_otp_cooldown_active(purpose=User.OTP_PURPOSE_VERIFY):
            raw_otp = user.generate_otp(purpose=User.OTP_PURPOSE_VERIFY)
            try:
                _deliver_otp_email(user, raw_otp)
            except Exception:
                logger.exception("SMTP delivery failure on resend OTP for user_id=%s", user.id)

        return Response(
            {"message": "If an unverified account exists for this email, a new OTP has been sent."},
            status=status.HTTP_200_OK,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        password = serializer.validated_data["password"]

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            # Equalize hashing cost to prevent email timing enumeration.
            check_password(password, _DUMMY_PASSWORD_HASH)
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)

        if not user.check_password(password) or not user.is_active:
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)

        if not user.is_verified:
            return Response(
                {"detail": "Email not verified. Please verify your OTP first.", "requires_verification": True},
                status=status.HTTP_403_FORBIDDEN,
            )

        tokens = get_tokens_for_user(user)
        response = Response(
            {
                "tokens": tokens,
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )
        _set_refresh_cookie(response, tokens["refresh"])
        return response


class CookieTokenRefreshView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        if not isinstance(request.data, dict):
            return Response({"detail": "JSON object expected."}, status=status.HTTP_400_BAD_REQUEST)
        cookie_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        body_token = request.data.get("refresh")
        raw_refresh = body_token or cookie_token
        if not raw_refresh:
            return Response({"detail": "Refresh token required."}, status=status.HTTP_401_UNAUTHORIZED)

        serializer = TokenRefreshSerializer(data={"refresh": raw_refresh})
        try:
            serializer.is_valid(raise_exception=True)
        except (TokenError, InvalidToken):
            response = Response({"detail": "Invalid or expired refresh token."}, status=status.HTTP_401_UNAUTHORIZED)
            _clear_refresh_cookie(response)
            return response

        data = serializer.validated_data
        new_refresh = data.get("refresh")
        if cookie_token and not body_token:
            # Keep rotated refresh token strictly inside the HttpOnly cookie for browser callers.
            response = Response({"access": data["access"]}, status=status.HTTP_200_OK)
        else:
            response = Response(data, status=status.HTTP_200_OK)
        if new_refresh:
            _set_refresh_cookie(response, new_refresh)
        return response


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_refresh = serializer.validated_data.get("refresh") or request.COOKIES.get(REFRESH_COOKIE_NAME)
        if raw_refresh:
            try:
                token = RefreshToken(raw_refresh)
                if str(token["user_id"]) != str(request.user.id):
                    return Response({"detail": "Token does not belong to current user."}, status=status.HTTP_403_FORBIDDEN)
                token.blacklist()
            except TokenError:
                response = Response({"detail": "Invalid or expired refresh token."}, status=status.HTTP_400_BAD_REQUEST)
                _clear_refresh_cookie(response)
                return response

        response = Response({"message": "Logged out successfully."}, status=status.HTTP_200_OK)
        _clear_refresh_cookie(response)
        return response


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        serializer = ResendOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user and not user.is_otp_cooldown_active(purpose=User.OTP_PURPOSE_RESET):
            raw_otp = user.generate_otp(purpose=User.OTP_PURPOSE_RESET)
            try:
                _deliver_otp_email(user, raw_otp, subject="Your GoalTrack Password Reset OTP")
            except Exception:
                logger.exception("SMTP delivery failure on reset OTP for user_id=%s", user.id)
        return Response({"message": "If an account exists for this email, a reset OTP has been sent."})


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        otp = serializer.validated_data["otp"]
        new_password = serializer.validated_data["new_password"]

        with transaction.atomic():
            user = User.objects.select_for_update().filter(email__iexact=email, is_active=True).first()
            if not user or not user.verify_otp(otp, expected_purpose=User.OTP_PURPOSE_RESET):
                return Response({"detail": "Invalid or expired OTP."}, status=status.HTTP_400_BAD_REQUEST)

            try:
                validate_password(new_password, user=user)
                user.set_password(new_password)
            except DjangoValidationError as exc:
                return Response({"new_password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

            user.clear_otp()
            user.save(update_fields=["password", "otp_code", "otp_purpose", "otp_created_at", "otp_failed_attempts"])
            _revoke_all_user_tokens(user)

        response = Response({"message": "Password reset successful. You can now sign in."})
        _clear_refresh_cookie(response)
        return response
