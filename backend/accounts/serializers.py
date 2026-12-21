from django.contrib.auth import get_user_model
from rest_framework import serializers

User = get_user_model()


class CleanEmailField(serializers.EmailField):
    def to_internal_value(self, data):
        return super().to_internal_value(data).strip().lower()


def validate_non_blank_password(value):
    if not value or not value.strip():
        raise serializers.ValidationError("Password cannot be blank or whitespace only.")
    return value


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "full_name", "is_verified", "created_at")


class SignupSerializer(serializers.Serializer):
    email = CleanEmailField()
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8, trim_whitespace=False)

    def validate_full_name(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Full name cannot be blank.")
        return cleaned

    def validate_password(self, value):
        return validate_non_blank_password(value)


class VerifyOTPSerializer(serializers.Serializer):
    email = CleanEmailField()
    otp = serializers.CharField(max_length=10)

    def validate_otp(self, value):
        return value.strip()


class ResendOTPSerializer(serializers.Serializer):
    email = CleanEmailField()


class LoginSerializer(serializers.Serializer):
    email = CleanEmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class ResetPasswordSerializer(VerifyOTPSerializer):
    new_password = serializers.CharField(write_only=True, min_length=8, trim_whitespace=False)

    def validate_new_password(self, value):
        return validate_non_blank_password(value)


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=False, allow_blank=True)
