"""Regression: dashboard configs are scoped to the authenticated staff user."""

import pytest
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient

from analytics.models import DashboardConfig
from tests.utils import TestUtils

LOCMEM_CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "dashboard-config-acl-cache",
    },
    "sessions": {
        "BACKEND": "django.core.cache.backends.dummy.DummyCache",
    },
    "api": {
        "BACKEND": "django.core.cache.backends.dummy.DummyCache",
    },
    "analytics": {
        "BACKEND": "django.core.cache.backends.dummy.DummyCache",
    },
}


@pytest.mark.django_db
class TestDashboardConfigAcl:
    def setup_method(self):
        self.coord_a = TestUtils.create_test_user(
            username="dash_cfg_a",
            email="dash_cfg_a@example.com",
            role="coordinator",
        )
        self.coord_b = TestUtils.create_test_user(
            username="dash_cfg_b",
            email="dash_cfg_b@example.com",
            role="coordinator",
        )
        self.config_a = DashboardConfig.objects.create(
            user=self.coord_a, config={"widgets": ["a"]}
        )
        self.config_b = DashboardConfig.objects.create(
            user=self.coord_b, config={"widgets": ["b"]}
        )
        self.client = APIClient()

    def test_coordinator_lists_only_own_config(self):
        self.client.force_authenticate(user=self.coord_a)
        response = self.client.get("/api/dashboard-configs/")
        assert response.status_code == 200
        rows = (
            response.data
            if isinstance(response.data, list)
            else response.data.get("results", [])
        )
        ids = {str(row["id"]) for row in rows}
        assert str(self.config_a.id) in ids
        assert str(self.config_b.id) not in ids

    def test_coordinator_cannot_retrieve_other_config(self):
        self.client.force_authenticate(user=self.coord_a)
        response = self.client.get(f"/api/dashboard-configs/{self.config_b.id}/")
        assert response.status_code == 404

    def test_create_forces_user_to_caller(self):
        self.client.force_authenticate(user=self.coord_a)
        response = self.client.post(
            "/api/dashboard-configs/",
            {"user": str(self.coord_b.id), "config": {"widgets": ["new"]}},
            format="json",
        )
        assert response.status_code == 201
        created = DashboardConfig.objects.get(pk=response.data["id"])
        assert created.user_id == self.coord_a.id

    def test_cannot_reassign_user_on_update(self):
        self.client.force_authenticate(user=self.coord_a)
        response = self.client.patch(
            f"/api/dashboard-configs/{self.config_a.id}/",
            {"user": str(self.coord_b.id), "config": {"widgets": ["updated"]}},
            format="json",
        )
        assert response.status_code == 200
        self.config_a.refresh_from_db()
        assert self.config_a.user_id == self.coord_a.id
        assert self.config_a.config == {"widgets": ["updated"]}

    def test_list_cache_is_scoped_per_user(self):
        """Real locmem cache must not leak user A's list response to user B."""
        with override_settings(CACHES=LOCMEM_CACHES):
            cache.clear()

            self.client.force_authenticate(user=self.coord_a)
            first = self.client.get("/api/dashboard-configs/")
            assert first.status_code == 200
            first_rows = (
                first.data
                if isinstance(first.data, list)
                else first.data.get("results", [])
            )
            first_ids = {str(row["id"]) for row in first_rows}
            assert str(self.config_a.id) in first_ids
            assert str(self.config_b.id) not in first_ids

            self.client.force_authenticate(user=self.coord_b)
            second = self.client.get("/api/dashboard-configs/")
            assert second.status_code == 200
            second_rows = (
                second.data
                if isinstance(second.data, list)
                else second.data.get("results", [])
            )
            second_ids = {str(row["id"]) for row in second_rows}
            assert str(self.config_b.id) in second_ids
            assert str(self.config_a.id) not in second_ids

    def test_retrieve_cache_is_scoped_per_user(self):
        """Real locmem cache must not serve user A's retrieve payload to user B."""
        with override_settings(CACHES=LOCMEM_CACHES):
            cache.clear()

            self.client.force_authenticate(user=self.coord_a)
            first = self.client.get(f"/api/dashboard-configs/{self.config_a.id}/")
            assert first.status_code == 200
            assert first.data["config"] == {"widgets": ["a"]}

            # Same URL as A's cached hit must not return A's body to B.
            self.client.force_authenticate(user=self.coord_b)
            leaked = self.client.get(f"/api/dashboard-configs/{self.config_a.id}/")
            assert leaked.status_code == 404

            own = self.client.get(f"/api/dashboard-configs/{self.config_b.id}/")
            assert own.status_code == 200
            assert own.data["config"] == {"widgets": ["b"]}
            assert str(own.data["id"]) == str(self.config_b.id)
