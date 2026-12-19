"""Refresh-token family tracking and reuse detection.

When refresh tokens rotate, the previous token is blacklisted. Presenting that
already-rotated token again is treated as theft: the entire token family is
revoked so the attacker's and the legitimate client's refresh tokens stop working.
"""

from __future__ import annotations

import logging
import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import BlacklistMixin, RefreshToken, UntypedToken

logger = logging.getLogger(__name__)

FAMILY_CLAIM = "fid"


class RefreshTokenFamily(models.Model):
    """A rotation chain of refresh tokens for one login session."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="refresh_token_families",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Refresh token family"
        verbose_name_plural = "Refresh token families"

    def __str__(self) -> str:
        state = "revoked" if self.revoked_at else "active"
        return f"family {self.id} ({state})"

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None


class RefreshTokenFamilyMember(models.Model):
    """Maps a refresh-token jti to its family for bulk revocation."""

    family = models.ForeignKey(
        RefreshTokenFamily,
        on_delete=models.CASCADE,
        related_name="members",
    )
    jti = models.CharField(max_length=255, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Refresh token family member"
        verbose_name_plural = "Refresh token family members"

    def __str__(self) -> str:
        return self.jti


def revoke_token_family(family_id: str | uuid.UUID) -> int:
    """Revoke a family and blacklist every outstanding member. Returns member count."""
    from rest_framework_simplejwt.token_blacklist.models import (
        BlacklistedToken,
        OutstandingToken,
    )

    with transaction.atomic():
        family = (
            RefreshTokenFamily.objects.select_for_update().filter(pk=family_id).first()
        )
        if family is None:
            return 0
        if family.revoked_at is None:
            family.revoked_at = timezone.now()
            family.save(update_fields=["revoked_at"])
        jtis = list(family.members.values_list("jti", flat=True))
        blacklisted = 0
        for ot in OutstandingToken.objects.filter(jti__in=jtis):
            _, created = BlacklistedToken.objects.get_or_create(token=ot)
            if created:
                blacklisted += 1
        logger.warning(
            "refresh token family revoked",
            extra={
                "family_id": str(family_id),
                "user_id": family.user_id,
                "member_count": len(jtis),
                "newly_blacklisted": blacklisted,
            },
        )
        return len(jtis)


class FamilyRefreshToken(RefreshToken):
    """Refresh token that carries a family id (``fid``) claim."""

    @classmethod
    def for_user(cls, user) -> FamilyRefreshToken:
        # Create claims via Token.for_user (skip BlacklistMixin.for_user so we can
        # set ``fid`` before the outstanding row stores ``str(token)``).
        token = super(BlacklistMixin, cls).for_user(user)
        family = RefreshTokenFamily.objects.create(user=user)
        token[FAMILY_CLAIM] = str(family.id)

        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
        from rest_framework_simplejwt.utils import datetime_from_epoch

        jti = token[api_settings.JTI_CLAIM]
        OutstandingToken.objects.create(
            user=user,
            jti=jti,
            token=str(token),
            created_at=token.current_time,
            expires_at=datetime_from_epoch(token["exp"]),
        )
        RefreshTokenFamilyMember.objects.create(family=family, jti=jti)
        return token


class FamilyTokenRefreshSerializer(TokenRefreshSerializer):
    """Rotate refresh tokens and revoke the whole family on reuse."""

    token_class = FamilyRefreshToken

    def validate(self, attrs: dict) -> dict[str, str]:
        raw = attrs["refresh"]
        fid, jti = self._peek_family_claims(raw)

        if (
            fid
            and RefreshTokenFamily.objects.filter(
                pk=fid, revoked_at__isnull=False
            ).exists()
        ):
            raise InvalidToken(_("Token family has been revoked"))

        if self._is_jti_blacklisted(jti):
            if fid:
                revoke_token_family(fid)
            raise InvalidToken(
                _("Refresh token reuse detected; token family has been revoked")
            )

        data = super().validate(attrs)

        if api_settings.ROTATE_REFRESH_TOKENS and data.get("refresh"):
            self._register_rotated_member(data["refresh"], fallback_fid=fid)

        return data

    def _peek_family_claims(self, raw: str) -> tuple[str | None, str]:
        """Verify signature/expiry without the blacklist check (reuse path)."""
        try:
            peek = UntypedToken(raw)
        except TokenError as exc:
            raise InvalidToken(exc.args[0]) from exc
        jti = peek.get(api_settings.JTI_CLAIM)
        if not jti:
            raise InvalidToken(_("Token has no id"))
        fid = peek.payload.get(FAMILY_CLAIM)
        return (str(fid) if fid else None, str(jti))

    @staticmethod
    def _is_jti_blacklisted(jti: str) -> bool:
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

        return BlacklistedToken.objects.filter(token__jti=jti).exists()

    def _register_rotated_member(
        self, new_refresh: str, *, fallback_fid: str | None
    ) -> None:
        try:
            token = self.token_class(new_refresh, verify=False)
        except TokenError:
            return
        fid = token.payload.get(FAMILY_CLAIM) or fallback_fid
        jti = token.payload.get(api_settings.JTI_CLAIM)
        if not fid or not jti:
            return
        family = RefreshTokenFamily.objects.filter(
            pk=fid, revoked_at__isnull=True
        ).first()
        if family is None:
            return
        RefreshTokenFamilyMember.objects.get_or_create(family=family, jti=str(jti))


class FamilyAwareLogoutMixin:
    """Optional helper: blacklist + revoke family when a refresh token is supplied."""

    @staticmethod
    def revoke_presented_refresh(refresh_token: str) -> None:
        try:
            peek = UntypedToken(refresh_token)
        except TokenError:
            return
        fid = peek.payload.get(FAMILY_CLAIM)
        if fid:
            revoke_token_family(fid)
            return
        try:
            RefreshToken(refresh_token).blacklist()
        except Exception:  # noqa: BLE001 — logout stays idempotent
            return
