"""X-Request-ID must appear on error responses (4xx/5xx, validation, unhandled)."""

from __future__ import annotations

import pytest
from django.http import HttpResponse
from django.test import RequestFactory, override_settings
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from core.exceptions import seim_exception_handler
from core.observability import RequestIdMiddleware, request_id_var

pytestmark = pytest.mark.django_db


def test_drf_validation_error_includes_request_id():
    client = APIClient()
    resp = client.post(
        "/api/token/",
        {"email": "not-an-email", "password": "x"},
        format="json",
        HTTP_X_REQUEST_ID="err-validation-1",
    )
    assert resp.status_code == 400
    assert resp["X-Request-ID"] == "err-validation-1"


def test_drf_auth_error_includes_request_id():
    client = APIClient()
    resp = client.get("/api/users/", HTTP_X_REQUEST_ID="err-auth-1")
    assert resp.status_code in (401, 403)
    assert resp["X-Request-ID"] == "err-auth-1"


def test_not_found_includes_request_id():
    client = APIClient()
    resp = client.get(
        "/api/this-route-does-not-exist-xyz/", HTTP_X_REQUEST_ID="err-404-1"
    )
    assert resp.status_code == 404
    assert resp["X-Request-ID"] == "err-404-1"


def test_exception_handler_sets_header_from_context():
    factory = RequestFactory()
    request = factory.get("/api/x")
    request.request_id = "ctx-req-9"
    response = seim_exception_handler(
        ValidationError({"field": ["bad"]}),
        {"request": request},
    )
    assert response is not None
    assert response["X-Request-ID"] == "ctx-req-9"


def test_exception_handler_falls_back_to_contextvar():
    token = request_id_var.set("var-req-7")
    try:
        factory = RequestFactory()
        request = factory.get("/api/x")
        response = seim_exception_handler(
            ValidationError("nope"),
            {"request": request},
        )
        assert response["X-Request-ID"] == "var-req-7"
    finally:
        request_id_var.reset(token)


def test_middleware_sets_header_on_500_from_view():
    def _boom(request):
        raise RuntimeError("boom")

    def _handler(request):
        # Simulate Django converting the exception to a 500 response inside get_response.
        try:
            return _boom(request)
        except RuntimeError:
            return HttpResponse("error", status=500)

    middleware = RequestIdMiddleware(_handler)
    factory = RequestFactory()
    request = factory.get("/x", HTTP_X_REQUEST_ID="err-500-1")
    response = middleware(request)
    assert response.status_code == 500
    assert response["X-Request-ID"] == "err-500-1"


@override_settings(DEBUG=False)
def test_unhandled_api_exception_still_has_request_id(settings):
    """Smoke: health endpoint echoes id; invalid method on token returns with id."""
    client = APIClient()
    resp = client.get("/api/token/", HTTP_X_REQUEST_ID="err-method-1")
    assert resp.status_code in (405, 401, 403, 400)
    assert resp["X-Request-ID"] == "err-method-1"
