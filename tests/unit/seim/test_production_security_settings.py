"""Production security defaults and SSL-redirect health exemptions."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from django.conf import settings
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.middleware.security import SecurityMiddleware

REPO_ROOT = Path(__file__).resolve().parents[3]
PRODUCTION_SETTINGS = REPO_ROOT / "seim" / "settings" / "production.py"


def _production_source() -> str:
    source = PRODUCTION_SETTINGS.read_text(encoding="utf-8")
    ast.parse(source)
    return source


class TestProductionSecuritySettingDefaults(SimpleTestCase):
    def test_production_source_sets_secure_cookies_and_headers(self):
        source = _production_source()
        self.assertRegex(
            source,
            re.compile(
                r'CSRF_COOKIE_SECURE\s*=\s*env\.bool\(\s*"CSRF_COOKIE_SECURE"\s*,\s*'
                r"default=True\s*\)"
            ),
        )
        self.assertRegex(
            source,
            re.compile(
                r'SESSION_COOKIE_SECURE\s*=\s*env\.bool\(\s*"SESSION_COOKIE_SECURE"\s*,\s*'
                r"default=True\s*\)"
            ),
        )
        self.assertRegex(
            source,
            re.compile(
                r'SECURE_SSL_REDIRECT\s*=\s*env\.bool\(\s*"SECURE_SSL_REDIRECT"\s*,\s*'
                r"default=False\s*\)"
            ),
        )
        self.assertRegex(
            source,
            re.compile(
                r'SECURE_HSTS_SECONDS\s*=\s*env\.int\(\s*"SECURE_HSTS_SECONDS"\s*,\s*'
                r"default=3600\s*\)"
            ),
        )
        self.assertRegex(
            source,
            re.compile(
                r'SECURE_HSTS_INCLUDE_SUBDOMAINS\s*=\s*env\.bool\(\s*'
                r'"SECURE_HSTS_INCLUDE_SUBDOMAINS"\s*,\s*default=True\s*\)',
                re.DOTALL,
            ),
        )
        self.assertRegex(
            source,
            re.compile(
                r'SECURE_HSTS_PRELOAD\s*=\s*env\.bool\(\s*"SECURE_HSTS_PRELOAD"\s*,\s*'
                r"default=False\s*\)"
            ),
        )
        self.assertIn("SECURE_CONTENT_TYPE_NOSNIFF = True", source)
        self.assertIn('X_FRAME_OPTIONS = "DENY"', source)

    def test_production_source_exempts_health_paths_from_ssl_redirect(self):
        source = _production_source()
        self.assertIn("SECURE_REDIRECT_EXEMPT", source)
        self.assertIn(r"^health/$", source)
        self.assertIn(r"^health/live/$", source)

    def test_local_prod_compose_does_not_disable_secure_cookies_or_hsts(self):
        text = (REPO_ROOT / "docker-compose.local-prod.yml").read_text(encoding="utf-8")
        self.assertIn("SECURE_SSL_REDIRECT=False", text)
        self.assertNotIn("SESSION_COOKIE_SECURE=False", text)
        self.assertNotIn("CSRF_COOKIE_SECURE=False", text)
        self.assertNotIn("SECURE_HSTS_SECONDS=0", text)


class TestHealthPathsSslRedirectExempt(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    @override_settings(
        SECURE_SSL_REDIRECT=True,
        SECURE_REDIRECT_EXEMPT=[r"^health/$", r"^health/live/$"],
    )
    def test_health_paths_are_not_redirected(self):
        middleware = SecurityMiddleware(get_response=lambda request: None)
        for path in ("/health/", "/health/live/"):
            request = self.factory.get(path)
            self.assertIsNone(middleware.process_request(request), path)

    @override_settings(
        SECURE_SSL_REDIRECT=True,
        SECURE_REDIRECT_EXEMPT=[r"^health/$", r"^health/live/$"],
    )
    def test_non_health_path_is_redirected(self):
        middleware = SecurityMiddleware(get_response=lambda request: None)
        request = self.factory.get("/seim/")
        response = middleware.process_request(request)
        self.assertIsNotNone(response)
        self.assertEqual(response.status_code, 301)

    def test_base_security_headers_remain_enabled_in_test_settings(self):
        # Inherited from base settings; production mirrors these as True/DENY.
        self.assertTrue(settings.SECURE_CONTENT_TYPE_NOSNIFF)
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")
