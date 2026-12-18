import logging
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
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


def _deliver_otp_email(user, raw_otp):
    send_mail(
        subject="Your GoalTrack Verification OTP",
        message=f"Hello {user.full_name},\n\nYour verification OTP is: {raw_otp}\nIt expires in 10 minutes.",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def _send_otp_or_502(user):
    raw_otp = user.generate_otp()
    try:
        _deliver_otp_email(user, raw_otp)
        return None
    except Exception:
        logger.exception("SMTP delivery failure for OTP email to user_id=%s", user.id)
        return Response(
            {"detail": "Failed to send verification email. Please try again shortly."},
            status=status.HTTP_502_BAD_GATEWAY,
        )


def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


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

        try:
            with transaction.atomic():
                existing = User.objects.select_for_update().filter(email__iexact=email).first()
                if existing and existing.is_verified:
                    return Response(
                        {"email": ["An account with this email already exists."]},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if existing:
                    existing.full_name = full_name
                    validate_password(password, user=existing)
                    existing.set_password(password)
                    existing.save(update_fields=["full_name", "password"])
                    user = existing
                else:
                    user = User.objects.create_user(email=email, full_name=full_name, password=password)
                raw_otp = user.generate_otp()
        except DjangoValidationError as exc:
            return Response({"password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        except IntegrityError:
            return Response(
                {"email": ["An account with this email already exists."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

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
            if not user:
                return Response({"detail": "Invalid or expired OTP."}, status=status.HTTP_400_BAD_REQUEST)

            if user.is_verified:
                return Response({"detail": "Email is already verified."}, status=status.HTTP_400_BAD_REQUEST)

            if not user.verify_otp(otp):
                return Response({"detail": "Invalid or expired OTP."}, status=status.HTTP_400_BAD_REQUEST)

            user.is_verified = True
            user.clear_otp()
            user.save(update_fields=["is_verified", "otp_code", "otp_created_at", "otp_failed_attempts"])

        return Response(
            {
                "message": "Email verified successfully.",
                "tokens": get_tokens_for_user(user),
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class ResendOTPView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        serializer = ResendOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        if user.is_verified:
            return Response({"detail": "Email is already verified."}, status=status.HTTP_400_BAD_REQUEST)

        if err := _send_otp_or_502(user):
            return err

        return Response({"message": "A new OTP has been sent to your email."}, status=status.HTTP_200_OK)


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
        if not user or not user.check_password(password) or not user.is_active:
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)

        if not user.is_verified:
            return Response(
                {"detail": "Email not verified. Please verify your OTP first.", "requires_verification": True},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(
            {
                "tokens": get_tokens_for_user(user),
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            token.blacklist()
        except TokenError:
            return Response({"detail": "Invalid or expired refresh token."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"message": "Logged out successfully."}, status=status.HTTP_200_OK)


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
        if user:
            raw_otp = user.generate_otp()
            try:
                _deliver_otp_email(user, raw_otp)
            except Exception:
                # Swallow SMTP failure into logs so response timing/status does not act as an account oracle.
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
            if not user or not user.verify_otp(otp):
                return Response({"detail": "Invalid or expired OTP."}, status=status.HTTP_400_BAD_REQUEST)

            try:
                validate_password(new_password, user=user)
                user.set_password(new_password)
            except DjangoValidationError as exc:
                return Response({"new_password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

            user.clear_otp()
            user.save(update_fields=["password", "otp_code", "otp_created_at", "otp_failed_attempts"])

        return Response({"message": "Password reset successful. You can now sign in."})
