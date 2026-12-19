"""Refresh-token family tracking and reuse detection."""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from accounts.token_family import (
    FAMILY_CLAIM,
    FamilyRefreshToken,
    RefreshTokenFamily,
    RefreshTokenFamilyMember,
    revoke_token_family,
)

User = get_user_model()

pytestmark = pytest.mark.django_db


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="family-user",
        email="family-user@example.com",
        password="SecurePass123!",
    )


def test_obtain_issues_family_claim(user):
    refresh = FamilyRefreshToken.for_user(user)
    fid = refresh[FAMILY_CLAIM]
    assert RefreshTokenFamily.objects.filter(
        pk=fid, user=user, revoked_at__isnull=True
    ).exists()
    assert RefreshTokenFamilyMember.objects.filter(
        family_id=fid, jti=refresh["jti"]
    ).exists()


def test_refresh_rotates_and_keeps_family(user):
    client = APIClient()
    refresh = FamilyRefreshToken.for_user(user)
    fid = refresh[FAMILY_CLAIM]
    old_jti = refresh["jti"]

    resp = client.post("/api/token/refresh/", {"refresh": str(refresh)}, format="json")
    assert resp.status_code == 200, resp.content
    new_refresh = FamilyRefreshToken(resp.data["refresh"])
    assert new_refresh[FAMILY_CLAIM] == fid
    assert new_refresh["jti"] != old_jti
    assert RefreshTokenFamilyMember.objects.filter(
        family_id=fid, jti=new_refresh["jti"]
    ).exists()
    assert BlacklistedToken.objects.filter(token__jti=old_jti).exists()


def test_reuse_of_rotated_refresh_revokes_entire_family(user):
    client = APIClient()
    refresh = FamilyRefreshToken.for_user(user)
    fid = str(refresh[FAMILY_CLAIM])
    old = str(refresh)

    first = client.post("/api/token/refresh/", {"refresh": old}, format="json")
    assert first.status_code == 200
    current = first.data["refresh"]

    reuse = client.post("/api/token/refresh/", {"refresh": old}, format="json")
    assert reuse.status_code == 401
    family = RefreshTokenFamily.objects.get(pk=fid)
    assert family.revoked_at is not None

    # Legitimate rotated token is also dead after family revoke on reuse.
    follow = client.post("/api/token/refresh/", {"refresh": current}, format="json")
    assert follow.status_code == 401


def test_revoke_token_family_blacklists_members(user):
    token = FamilyRefreshToken.for_user(user)
    fid = token[FAMILY_CLAIM]
    count = revoke_token_family(fid)
    assert count == 1
    assert RefreshTokenFamily.objects.get(pk=fid).revoked_at is not None
    assert BlacklistedToken.objects.filter(token__jti=token["jti"]).exists()
