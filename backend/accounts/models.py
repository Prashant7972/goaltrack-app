import secrets
from datetime import timedelta
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.contrib.auth.password_validation import validate_password
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    def normalize_email(self, email):
        return (super().normalize_email(email) or "").strip().lower()

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        if password is not None:
            validate_password(password, user=user)
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_verified", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    MAX_OTP_ATTEMPTS = 5
    OTP_EXPIRY_MINUTES = 10
    OTP_COOLDOWN_SECONDS = 60
    OTP_PURPOSE_VERIFY = "verify_email"
    OTP_PURPOSE_RESET = "reset_password"

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    otp_code = models.CharField(max_length=128, blank=True, null=True)
    otp_purpose = models.CharField(max_length=20, blank=True, default="")
    otp_created_at = models.DateTimeField(blank=True, null=True)
    otp_failed_attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    def is_otp_cooldown_active(self, purpose=None):
        if not self.otp_created_at:
            return False
        if purpose and self.otp_purpose != purpose:
            return False
        return timezone.now() < self.otp_created_at + timedelta(seconds=self.OTP_COOLDOWN_SECONDS)

    def generate_otp(self, purpose=OTP_PURPOSE_VERIFY):
        raw_otp = f"{secrets.randbelow(900000) + 100000}"
        self.otp_code = make_password(raw_otp)
        self.otp_purpose = purpose
        self.otp_created_at = timezone.now()
        self.otp_failed_attempts = 0
        self.save(update_fields=["otp_code", "otp_purpose", "otp_created_at", "otp_failed_attempts"])
        return raw_otp

    def clear_otp(self):
        self.otp_code = None
        self.otp_purpose = ""
        self.otp_created_at = None
        self.otp_failed_attempts = 0

    def verify_otp(self, otp, expected_purpose=None):
        if not self.otp_code or not self.otp_created_at:
            return False
        if expected_purpose and self.otp_purpose != expected_purpose:
            return False
        expired = timezone.now() > self.otp_created_at + timedelta(minutes=self.OTP_EXPIRY_MINUTES)
        if expired or self.otp_failed_attempts >= self.MAX_OTP_ATTEMPTS:
            self.clear_otp()
            self.save(update_fields=["otp_code", "otp_purpose", "otp_created_at", "otp_failed_attempts"])
            return False
        if not check_password(otp, self.otp_code):
            self.otp_failed_attempts += 1
            if self.otp_failed_attempts >= self.MAX_OTP_ATTEMPTS:
                self.otp_code = None
                self.otp_purpose = ""
                self.otp_created_at = None
            self.save(update_fields=["otp_code", "otp_purpose", "otp_created_at", "otp_failed_attempts"])
            return False
        return True

    def __str__(self):
        return self.email
