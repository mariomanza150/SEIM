"""Regression tests for Wagtail 8 ``construct_wagtail_userbar`` hook signature."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from django.conf import settings
from django.test import RequestFactory


def _require_cms():
    if "cms" not in settings.INSTALLED_APPS or not any(
        a.startswith("wagtail") for a in settings.INSTALLED_APPS
    ):
        pytest.skip("Wagtail/CMS not in INSTALLED_APPS for this settings module")


def _request_with_user(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


def test_hide_userbar_accepts_wagtail8_three_arg_signature():
    """Hook must accept (request, items, page) required by Wagtail 8+."""
    _require_cms()

    from cms.wagtail_hooks import hide_userbar_for_non_editors

    user = SimpleNamespace(
        is_authenticated=True,
        is_staff=True,
        is_superuser=False,
        has_role=lambda _role: False,
    )
    items = ["edit", "explore"]
    page = MagicMock(name="page")

    hide_userbar_for_non_editors(_request_with_user(user), items, page)
    assert items == ["edit", "explore"]


def test_hide_userbar_clears_items_for_non_editor_with_page_arg():
    _require_cms()

    from cms.wagtail_hooks import hide_userbar_for_non_editors

    user = SimpleNamespace(
        is_authenticated=True,
        is_staff=False,
        is_superuser=False,
        has_role=lambda _role: False,
    )
    items = ["edit", "explore"]
    page = MagicMock(name="page")

    hide_userbar_for_non_editors(_request_with_user(user), items, page)
    assert items == []


def test_hide_userbar_preserves_items_for_staff_editor_with_page_arg():
    _require_cms()

    from cms.wagtail_hooks import hide_userbar_for_non_editors

    user = SimpleNamespace(
        is_authenticated=True,
        is_staff=True,
        is_superuser=False,
        has_role=lambda _role: False,
    )
    items = ["edit", "explore"]
    page = MagicMock(name="page")

    hide_userbar_for_non_editors(_request_with_user(user), items, page)
    assert items == ["edit", "explore"]


def test_hide_userbar_preserves_items_for_role_editor_with_page_arg():
    _require_cms()

    from cms.wagtail_hooks import hide_userbar_for_non_editors

    user = SimpleNamespace(
        is_authenticated=True,
        is_staff=False,
        is_superuser=False,
        has_role=lambda role: role in {"admin", "responsible"},
    )
    items = ["edit"]
    page = MagicMock(name="page")

    hide_userbar_for_non_editors(_request_with_user(user), items, page)
    assert items == ["edit"]


def test_hide_userbar_clears_items_for_anonymous_user_with_page_arg():
    _require_cms()

    from cms.wagtail_hooks import hide_userbar_for_non_editors

    user = SimpleNamespace(is_authenticated=False)
    items = ["edit"]
    page = MagicMock(name="page")

    hide_userbar_for_non_editors(_request_with_user(user), items, page)
    assert items == []
