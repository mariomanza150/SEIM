"""DRF exception handling that preserves request correlation IDs."""

from __future__ import annotations

from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from core.observability import request_id_var

REQUEST_ID_HEADER = "X-Request-ID"


def _request_id_from_context(context: dict) -> str | None:
    request = context.get("request")
    if request is not None:
        rid = getattr(request, "request_id", None)
        if rid:
            return str(rid)
    return request_id_var.get()


def seim_exception_handler(exc, context: dict) -> Response | None:
    """Wrap DRF's handler so every error Response carries ``X-Request-ID``."""
    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    request_id = _request_id_from_context(context)
    if request_id:
        response[REQUEST_ID_HEADER] = request_id
    return response
