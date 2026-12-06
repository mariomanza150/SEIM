"""Regression: dashboard configs are scoped to the authenticated staff user."""

import pytest
from rest_framework.test import APIClient

from analytics.models import DashboardConfig
from tests.utils import TestUtils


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
