"""
Full-stack WebSocket JWT auth tests (middleware + consumer).

Ensures access tokens are accepted via Sec-WebSocket-Protocol and never
required (or honored by default) in the URL query string.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from asgiref.sync import sync_to_async
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from notifications.jwt_middleware import (
    WS_CLOSE_UNAUTHORIZED,
    WS_JWT_SUBPROTOCOL,
    JWTAuthMiddlewareStack,
)
from notifications.routing import websocket_urlpatterns

User = get_user_model()


def _ws_application():
    return JWTAuthMiddlewareStack(URLRouter(websocket_urlpatterns))


async def _make_user(username: str, email: str):
    return await sync_to_async(User.objects.create_user)(
        username=username, email=email, password="testpass123"
    )


async def _access_token_for(user) -> str:
    def _issue():
        return str(RefreshToken.for_user(user).access_token)

    return await sync_to_async(_issue)()


async def _expired_access_token_for(user) -> str:
    def _issue():
        token = AccessToken.for_user(user)
        token.set_exp(
            from_time=timezone.now() - timedelta(hours=2),
            lifetime=timedelta(hours=1),
        )
        return str(token)

    return await sync_to_async(_issue)()


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
class TestWebSocketJwtAuthStack:
    async def test_connect_with_valid_subprotocol_jwt(self):
        user = await _make_user("ws_auth_ok", "ws_auth_ok@example.com")
        token = await _access_token_for(user)

        communicator = WebsocketCommunicator(
            _ws_application(),
            "/ws/notifications/",
            subprotocols=[WS_JWT_SUBPROTOCOL, token],
        )
        connected, negotiated = await communicator.connect()

        assert connected is True
        assert negotiated == WS_JWT_SUBPROTOCOL
        response = await communicator.receive_json_from()
        assert response["type"] == "connection_established"
        assert response["user_id"] == str(user.id)

        await communicator.disconnect()

    async def test_connect_url_contains_no_token_query(self):
        """Path used by the stack must not include a token query param."""
        user = await _make_user("ws_auth_path", "ws_auth_path@example.com")
        token = await _access_token_for(user)
        path = "/ws/notifications/"

        assert "token=" not in path
        assert token not in path

        communicator = WebsocketCommunicator(
            _ws_application(),
            path,
            subprotocols=[WS_JWT_SUBPROTOCOL, token],
        )
        connected, _ = await communicator.connect()
        assert connected is True
        await communicator.receive_json_from()
        await communicator.disconnect()

    async def test_reject_missing_auth(self):
        communicator = WebsocketCommunicator(
            _ws_application(),
            "/ws/notifications/",
        )
        connected, close_code = await communicator.connect()
        assert connected is False
        assert close_code == WS_CLOSE_UNAUTHORIZED

    async def test_reject_invalid_subprotocol_jwt(self):
        communicator = WebsocketCommunicator(
            _ws_application(),
            "/ws/notifications/",
            subprotocols=[WS_JWT_SUBPROTOCOL, "not.a.valid.jwt"],
        )
        connected, close_code = await communicator.connect()
        assert connected is False
        assert close_code == WS_CLOSE_UNAUTHORIZED

    async def test_reject_expired_subprotocol_jwt(self):
        user = await _make_user("ws_auth_exp", "ws_auth_exp@example.com")
        token = await _expired_access_token_for(user)

        communicator = WebsocketCommunicator(
            _ws_application(),
            "/ws/notifications/",
            subprotocols=[WS_JWT_SUBPROTOCOL, token],
        )
        connected, close_code = await communicator.connect()
        assert connected is False
        assert close_code == WS_CLOSE_UNAUTHORIZED

    async def test_reject_query_jwt_when_disabled(self):
        user = await _make_user("ws_auth_qoff", "ws_auth_qoff@example.com")
        token = await _access_token_for(user)

        with override_settings(WEBSOCKET_ALLOW_QUERY_JWT=False):
            communicator = WebsocketCommunicator(
                _ws_application(),
                f"/ws/notifications/?token={token}",
            )
            connected, close_code = await communicator.connect()

        assert connected is False
        assert close_code == WS_CLOSE_UNAUTHORIZED

    async def test_accept_query_jwt_only_when_explicitly_enabled(self):
        user = await _make_user("ws_auth_qon", "ws_auth_qon@example.com")
        token = await _access_token_for(user)

        with override_settings(WEBSOCKET_ALLOW_QUERY_JWT=True):
            communicator = WebsocketCommunicator(
                _ws_application(),
                f"/ws/notifications/?token={token}",
            )
            connected, _ = await communicator.connect()

        assert connected is True
        response = await communicator.receive_json_from()
        assert response["type"] == "connection_established"
        assert response["user_id"] == str(user.id)
        await communicator.disconnect()

    async def test_subprotocol_preferred_over_query_token(self):
        user = await _make_user("ws_auth_pref", "ws_auth_pref@example.com")
        good = await _access_token_for(user)

        with override_settings(WEBSOCKET_ALLOW_QUERY_JWT=True):
            communicator = WebsocketCommunicator(
                _ws_application(),
                "/ws/notifications/?token=wrong-token",
                subprotocols=[WS_JWT_SUBPROTOCOL, good],
            )
            connected, negotiated = await communicator.connect()

        assert connected is True
        assert negotiated == WS_JWT_SUBPROTOCOL
        response = await communicator.receive_json_from()
        assert response["user_id"] == str(user.id)
        await communicator.disconnect()
