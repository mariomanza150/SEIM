"""
Custom JWT views that accept email (instead of username) for Vue.js frontend login.
"""

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.token_family import FamilyRefreshToken, FamilyTokenRefreshSerializer
from core.throttling import BurstRateThrottle

User = get_user_model()


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Accept 'email' and 'password' for login (Vue app sends email)."""

    username_field = "email"
    token_class = FamilyRefreshToken

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"] = serializers.EmailField(write_only=True)
        if "username" in self.fields:
            del self.fields["username"]
        if "password" not in self.fields:
            self.fields["password"] = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = attrs.get("email")
        password = attrs.get("password")
        if not email or not password:
            raise serializers.ValidationError("Email and password are required.")
        user = User.objects.filter(email=email).first()
        if not user or not user.check_password(password):
            raise serializers.ValidationError("Invalid email or password.")
        if not user.is_active:
            raise serializers.ValidationError("User account is disabled.")
        refresh = self.get_token(user)
        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
        }


class CustomTokenObtainPairView(TokenObtainPairView):
    """JWT token view that accepts email + password."""

    serializer_class = CustomTokenObtainPairSerializer
    throttle_classes = [BurstRateThrottle]


class CustomTokenRefreshView(TokenRefreshView):
    """Refresh with token-family reuse detection (revokes the whole family on reuse)."""

    serializer_class = FamilyTokenRefreshSerializer
    throttle_classes = [BurstRateThrottle]
