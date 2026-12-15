"""Tests for per-email resend-verification cooldown and enumeration safety."""

import uuid
from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework import status

from accounts.resend_verification import (
    mark_resend_verification_sent,
)
from accounts.views import ResendVerificationEmailView
from tests.utils import APITestCase, TestUtils

LOC_MEM_CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "resend-verification-tests",
    }
}

GENERIC_MESSAGE = ResendVerificationEmailView.GENERIC_ACK_MESSAGE


@override_settings(CACHES=LOC_MEM_CACHE)
class TestResendVerificationAPI(APITestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("accounts:resend_verification")
        self.uid = uuid.uuid4().hex[:8]
        cache.clear()

    def _assert_generic_200(self, response):
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data.get("message"), GENERIC_MESSAGE)

    def test_unverified_returns_generic_200(self):
        email = f"unverified_{self.uid}@example.com"
        TestUtils.create_test_user(email=email, is_email_verified=False)

        response = self.client.post(self.url, {"email": email}, format="json")
        self._assert_generic_200(response)

    def test_verified_returns_generic_200(self):
        email = f"verified_{self.uid}@example.com"
        TestUtils.create_test_user(email=email, is_email_verified=True)

        response = self.client.post(self.url, {"email": email}, format="json")
        self._assert_generic_200(response)

    def test_unknown_returns_generic_200(self):
        email = f"unknown_{self.uid}@example.com"

        response = self.client.post(self.url, {"email": email}, format="json")
        self._assert_generic_200(response)

    def test_verified_unverified_unknown_identical(self):
        """All three cases must share status and message (no enumeration)."""
        verified = f"verified_{self.uid}@example.com"
        unknown = f"unknown_{self.uid}@example.com"
        unverified = f"unverified_{self.uid}@example.com"
        TestUtils.create_test_user(email=verified, is_email_verified=True)
        TestUtils.create_test_user(email=unverified, is_email_verified=False)

        verified_resp = self.client.post(self.url, {"email": verified}, format="json")
        unknown_resp = self.client.post(self.url, {"email": unknown}, format="json")
        unverified_resp = self.client.post(
            self.url, {"email": unverified}, format="json"
        )

        self._assert_generic_200(verified_resp)
        self._assert_generic_200(unknown_resp)
        self._assert_generic_200(unverified_resp)
        self.assertEqual(verified_resp.data, unknown_resp.data)
        self.assertEqual(unknown_resp.data, unverified_resp.data)

    def test_cooldown_returns_generic_200_without_sending(self):
        email = f"unverified_{self.uid}@example.com"
        TestUtils.create_test_user(email=email, is_email_verified=False)

        first = self.client.post(self.url, {"email": email}, format="json")
        self._assert_generic_200(first)

        with patch(
            "accounts.services.AccountService.send_verification_email"
        ) as send_email:
            second = self.client.post(self.url, {"email": email}, format="json")
            self._assert_generic_200(second)
            send_email.assert_not_called()

    def test_cooldown_matches_unknown_response(self):
        email = f"unverified_{self.uid}@example.com"
        unknown = f"unknown_{self.uid}@example.com"
        TestUtils.create_test_user(email=email, is_email_verified=False)

        self.client.post(self.url, {"email": email}, format="json")
        cooldown = self.client.post(self.url, {"email": email}, format="json")
        unknown_resp = self.client.post(self.url, {"email": unknown}, format="json")

        self._assert_generic_200(cooldown)
        self._assert_generic_200(unknown_resp)
        self.assertEqual(cooldown.data, unknown_resp.data)

    def test_different_email_still_allowed(self):
        email_a = f"a_{self.uid}@example.com"
        email_b = f"b_{self.uid}@example.com"
        TestUtils.create_test_user(email=email_a, is_email_verified=False)
        TestUtils.create_test_user(email=email_b, is_email_verified=False)

        first = self.client.post(self.url, {"email": email_a}, format="json")
        self._assert_generic_200(first)

        other = self.client.post(self.url, {"email": email_b}, format="json")
        self._assert_generic_200(other)

    def test_already_verified_twice_still_200_not_429(self):
        email = f"verified_{self.uid}@example.com"
        TestUtils.create_test_user(email=email, is_email_verified=True)

        first = self.client.post(self.url, {"email": email}, format="json")
        second = self.client.post(self.url, {"email": email}, format="json")

        self._assert_generic_200(first)
        self._assert_generic_200(second)

    def test_mark_helper_cooldown_is_silent_200(self):
        email = f"helper_{self.uid}@example.com"
        TestUtils.create_test_user(email=email, is_email_verified=False)
        mark_resend_verification_sent(email)

        with patch(
            "accounts.services.AccountService.send_verification_email"
        ) as send_email:
            response = self.client.post(self.url, {"email": email}, format="json")
            self._assert_generic_200(response)
            send_email.assert_not_called()
