"""
Test Core Views

Comprehensive tests for core application views.
"""

from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, TestCase, override_settings

from application_forms.models import FormType
from core.views import DynamicFormFromSchema

User = get_user_model()


class TestBrandingApi(SimpleTestCase):
    """Public branding endpoint for SPA shell."""

    _SENSITIVE_KEYS = (
        "email",
        "phone",
        "address",
        "website",
        "location",
        "department",
        "social_facebook",
        "social_twitter",
        "social_instagram",
    )

    @override_settings(
        INSTITUTION_NAME="SEIM",
        INSTITUTION_SHORT_NAME="SEIM",
        INSTITUTION_TAGLINE="Student Exchange",
        INSTITUTION_NAV_BRAND="SEIM",
        INSTITUTION_LOGO_URL="",
        INSTITUTION_THEME_CSS="example/theme.css",
        INSTITUTION_THEME={
            "primary": "#2E5790",
            "primary_light": "#3251AC",
            "primary_dark": "#1E3A5F",
            "accent": "#BF9B4C",
            "accent_light": "#EDB621",
            "accent_dark": "#A6863D",
            "navy": "#1E3A5F",
            "orange": "#E67E22",
            "text": "#2C3E50",
        },
    )
    def test_branding_api_returns_configured_institution_fields(self):
        response = self.client.get("/api/branding/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["name"], "SEIM")
        self.assertEqual(data["short_name"], "SEIM")
        self.assertEqual(data["tagline"], "Student Exchange")
        self.assertEqual(data["nav_brand"], "SEIM")
        self.assertEqual(data["logo_url"], "")
        self.assertEqual(data["theme_css"], "example/theme.css")
        self.assertEqual(data["theme"]["primary"], "#2E5790")
        self.assertEqual(data["theme"]["accent"], "#BF9B4C")
        for key in (
            "name",
            "short_name",
            "tagline",
            "nav_brand",
            "logo_url",
            "theme_css",
            "theme",
        ):
            self.assertIn(key, data)
        for key in self._SENSITIVE_KEYS:
            self.assertNotIn(key, data)

    @override_settings(
        INSTITUTION_NAME="Example University",
        INSTITUTION_SHORT_NAME="EXU",
        INSTITUTION_TAGLINE="Student Mobility",
        INSTITUTION_NAV_BRAND="EXU Mobility",
        INSTITUTION_LOGO_URL="/static/exampleu/logos/institution-logo.png",
        INSTITUTION_THEME_CSS="exampleu/theme.css",
        INSTITUTION_THEME={
            "primary": "#111111",
            "primary_light": "#222222",
            "primary_dark": "#000000",
            "accent": "#ABCDEF",
            "accent_light": "#BCDEF0",
            "accent_dark": "#9ABCDE",
            "navy": "#012345",
            "orange": "#FEDCBA",
            "text": "#333333",
        },
    )
    def test_branding_api_respects_settings_override(self):
        response = self.client.get("/api/branding/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["name"], "Example University")
        self.assertEqual(data["short_name"], "EXU")
        self.assertEqual(data["tagline"], "Student Mobility")
        self.assertEqual(data["nav_brand"], "EXU Mobility")
        self.assertEqual(
            data["logo_url"], "/static/exampleu/logos/institution-logo.png"
        )
        self.assertEqual(data["theme_css"], "exampleu/theme.css")
        self.assertEqual(data["theme"]["primary"], "#111111")
        self.assertEqual(data["theme"]["accent"], "#ABCDEF")
        for key in self._SENSITIVE_KEYS:
            self.assertNotIn(key, data)


class TestHealthLiveView(SimpleTestCase):
    """Liveness endpoint must not depend on Postgres/Redis."""

    def test_health_live_returns_200(self):
        response = self.client.get("/health/live/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "live")
        self.assertIn("version", data)
        self.assertIn("environment", data)


@pytest.mark.django_db
class TestHealthCheckView(TestCase):
    """Test health check endpoint."""

    def setUp(self):
        """Set up test client."""
        self.client = Client()

    def test_health_check_success(self):
        """Contract shape: status, version, environment, checks."""
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("version", data)
        self.assertIn("environment", data)
        self.assertEqual(set(data["checks"]), {"db", "cache", "redis", "ms_graph"})
        self.assertIn(b'"status":"ok"', response.content)

    def test_health_check_database_healthy(self):
        """Test health check reports database as ok."""
        response = self.client.get("/health/")

        data = response.json()
        self.assertEqual(data["checks"]["db"]["status"], "ok")
        self.assertIn("latency_ms", data["checks"]["db"])

    def test_health_check_dummy_cache_is_skipped(self):
        """DummyCache (test settings) cannot round-trip, so the check is skipped."""
        response = self.client.get("/health/")

        data = response.json()
        self.assertEqual(data["checks"]["cache"], {"status": "skipped"})

    @patch("core.views.connection")
    def test_health_check_database_unhealthy(self, mock_connection):
        """Database failure is critical: status down, HTTP 503."""
        mock_cursor = MagicMock()
        mock_cursor.execute.side_effect = Exception("Database connection failed")
        mock_connection.cursor.return_value.__enter__.return_value = mock_cursor

        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 503)
        data = response.json()
        self.assertEqual(data["status"], "down")
        self.assertEqual(data["checks"]["db"]["status"], "error")
        self.assertEqual(data["checks"]["db"]["error"], "Exception")
        self.assertNotIn("Database connection failed", response.content.decode())

    @patch("core.views.cache")
    @override_settings(
        CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    )
    def test_health_check_cache_unhealthy(self, mock_cache):
        """Cache failure is non-critical: status degraded, HTTP 200."""
        mock_cache.set.side_effect = Exception("Cache connection failed")

        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "degraded")
        self.assertEqual(data["checks"]["cache"]["status"], "error")

    @patch("core.views.redis")
    @override_settings(REDIS_URL="redis://localhost:6379/0")
    def test_health_check_redis_healthy(self, mock_redis):
        """Test health check reports redis as ok when configured."""
        mock_redis_instance = MagicMock()
        mock_redis_instance.ping.return_value = True
        mock_redis.from_url.return_value = mock_redis_instance

        response = self.client.get("/health/")

        data = response.json()
        self.assertEqual(data["checks"]["redis"]["status"], "ok")
        mock_redis_instance.close.assert_called_once()

    @patch("core.views.redis")
    @override_settings(REDIS_URL="redis://localhost:6379/0")
    def test_health_check_redis_unhealthy(self, mock_redis):
        """Redis failure is non-critical: status degraded, HTTP 200."""
        mock_redis.from_url.side_effect = Exception("Redis connection failed")

        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "degraded")
        self.assertEqual(data["checks"]["redis"]["status"], "error")

    @override_settings(REDIS_URL=None)
    def test_health_check_redis_not_configured(self):
        """Test health check when redis not configured."""
        response = self.client.get("/health/")

        data = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data["checks"]["redis"], {"status": "skipped"})

    def test_health_check_echoes_request_id(self):
        response = self.client.get("/health/", HTTP_X_REQUEST_ID="req-42")

        self.assertEqual(response["X-Request-ID"], "req-42")

    def test_health_check_ms_graph_skipped_by_default(self):
        response = self.client.get("/health/")
        data = response.json()
        self.assertEqual(data["checks"]["ms_graph"], {"status": "skipped"})

    @override_settings(
        EMAIL_BACKEND="core.email.backends.MicrosoftGraphEmailBackend",
        CACHES={
            "default": {
                "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                "LOCATION": "health-ms-graph",
            }
        },
    )
    def test_health_check_ms_graph_degraded_when_reconnect_required(self):
        from django.core.cache import cache

        from core.email.ms_graph import RECONNECT_MESSAGE, mark_reconnect_required

        cache.clear()
        mark_reconnect_required(error_code="invalid_grant", http_status=400)
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "degraded")
        self.assertEqual(data["checks"]["ms_graph"]["status"], "error")
        self.assertEqual(data["checks"]["ms_graph"]["detail"], RECONNECT_MESSAGE)
        cache.clear()


@pytest.mark.django_db
class TestOpsNoticesAPIView(TestCase):
    """Staff ops notices for Graph reconnect."""

    def setUp(self):
        from rest_framework.test import APIClient

        from accounts.models import Role

        self.client = APIClient()
        self.admin_role = Role.objects.get_or_create(name="admin")[0]
        self.admin = User.objects.create_user(
            username="opsadmin", email="opsadmin@example.com", password="testpass123"
        )
        self.admin.roles.add(self.admin_role)
        self.student = User.objects.create_user(
            username="opsstudent",
            email="opsstudent@example.com",
            password="testpass123",
        )

    def test_student_forbidden(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.get("/api/ops-notices/")
        self.assertEqual(response.status_code, 403)

    @override_settings(
        EMAIL_BACKEND="core.email.backends.MicrosoftGraphEmailBackend",
        CACHES={
            "default": {
                "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                "LOCATION": "ops-notices-ms-graph",
            }
        },
    )
    def test_admin_sees_graph_reconnect_notice(self):
        from django.core.cache import cache

        from core.email.ms_graph import RECONNECT_MESSAGE, mark_reconnect_required

        cache.clear()
        mark_reconnect_required(error_code="invalid_grant", http_status=400)
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/ops-notices/")
        self.assertEqual(response.status_code, 200)
        notices = response.json()["notices"]
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices[0]["id"], "ms_graph_reconnect")
        self.assertEqual(notices[0]["message"], RECONNECT_MESSAGE)
        cache.clear()


@pytest.mark.django_db
class TestContactFormView(TestCase):
    """Test contact form view."""

    def setUp(self):
        """Set up test data."""
        self.client = Client()
        self.user = User.objects.create_user(
            username="testuser", email="test@test.com", password="testpass123"
        )

    def test_contact_form_get_with_form(self):
        """Test GET request displays form when available."""
        # Create a contact form
        FormType.objects.create(
            name="Contact Form",
            form_type="feedback",
            is_active=True,
            schema={
                "properties": {
                    "name": {"type": "string", "title": "Name"},
                    "email": {"type": "string", "format": "email", "title": "Email"},
                    "message": {"type": "string", "maxLength": 500, "title": "Message"},
                },
                "required": ["name", "email", "message"],
            },
        )

        response = self.client.get("/contact/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"name", response.content)
        self.assertIn(b"email", response.content)
        self.assertIn(b"message", response.content)

    def test_contact_form_get_no_form_configured(self):
        """Test GET request when no form is configured."""
        # Don't create any forms
        response = self.client.get("/contact/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"No contact form configured", response.content)

    def test_contact_form_get_only_inactive_forms(self):
        """Test GET when only inactive forms exist."""
        FormType.objects.create(
            name="Inactive Form",
            form_type="feedback",
            is_active=False,
            schema={"properties": {"field": {"type": "string"}}},
        )

        response = self.client.get("/contact/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"No contact form configured", response.content)

    @patch("core.views.FormType.objects.filter")
    def test_contact_form_get_error_handling(self, mock_filter):
        """Test GET request handles errors gracefully."""
        mock_filter.side_effect = Exception("Database error")

        response = self.client.get("/contact/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Error loading contact form", response.content)


@pytest.mark.django_db
class TestContactFormSubmitView(TestCase):
    """Test contact form submission view."""

    def setUp(self):
        """Set up test data."""
        self.client = Client()
        self.user = User.objects.create_user(
            username="testuser", email="test@test.com", password="testpass123"
        )

        self.form_type = FormType.objects.create(
            name="Contact Form",
            form_type="feedback",
            is_active=True,
            schema={
                "properties": {
                    "name": {"type": "string", "title": "Name"},
                    "email": {"type": "string", "format": "email", "title": "Email"},
                    "message": {"type": "string", "maxLength": 500, "title": "Message"},
                },
                "required": ["name", "email", "message"],
            },
        )

    def test_contact_form_submit_valid_authenticated(self):
        """Test POST with valid data when authenticated."""
        self.client.login(username="testuser", password="testpass123")

        data = {
            "name": "John Doe",
            "email": "john@example.com",
            "message": "Test message",
        }

        response = self.client.post("/contact/submit/", data)

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Thank you for your submission", response.content)

    def test_contact_form_submit_valid_anonymous(self):
        """Test POST with valid data when not authenticated."""
        data = {
            "name": "John Doe",
            "email": "john@example.com",
            "message": "Test message",
        }

        response = self.client.post("/contact/submit/", data)

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Thank you for your submission", response.content)

    def test_contact_form_submit_invalid_missing_required(self):
        """Test POST with missing required field."""
        data = {
            "name": "John Doe",
            "email": "john@example.com",
            # Missing required 'message' field
        }

        response = self.client.post("/contact/submit/", data)

        # Should re-render form with errors
        self.assertEqual(response.status_code, 200)
        # Should not show thank you message
        self.assertNotIn(b"Thank you for your submission", response.content)

    def test_contact_form_submit_invalid_email(self):
        """Test POST with invalid email format."""
        data = {"name": "John Doe", "email": "invalid-email", "message": "Test message"}

        response = self.client.post("/contact/submit/", data)

        # Should re-render form with errors
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"Thank you for your submission", response.content)

    def test_contact_form_submit_no_form_configured(self):
        """Test POST when no form is configured."""
        # Delete the form
        self.form_type.delete()

        data = {"name": "John Doe", "email": "john@example.com", "message": "Test"}

        response = self.client.post("/contact/submit/", data)

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"No contact form configured", response.content)

    @patch("core.views.FormType.objects.filter")
    def test_contact_form_submit_error_handling(self, mock_filter):
        """Test POST handles errors gracefully."""
        mock_filter.side_effect = Exception("Database error")

        data = {"name": "John Doe", "email": "john@example.com", "message": "Test"}

        response = self.client.post("/contact/submit/", data)

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Error processing your submission", response.content)

    @patch("application_forms.models.FormSubmission.objects.create")
    def test_contact_form_submit_save_error_still_succeeds(self, mock_create):
        """Test that submission succeeds even if save fails."""
        mock_create.side_effect = Exception("Save failed")

        data = {
            "name": "John Doe",
            "email": "john@example.com",
            "message": "Test message",
        }

        response = self.client.post("/contact/submit/", data)

        # Should still show success message
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Thank you for your submission", response.content)


@pytest.mark.django_db
class TestDynamicFormFromSchemaCoreViews(TestCase):
    """Test DynamicFormFromSchema in core/views.py."""

    def test_string_field_generation(self):
        """Test generating string field."""
        schema = {
            "properties": {"name": {"type": "string", "title": "Full Name"}},
            "required": ["name"],
        }

        form_type = FormType.objects.create(name="Test Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        self.assertIn("name", form.fields)
        self.assertTrue(form.fields["name"].required)
        self.assertEqual(form.fields["name"].label, "Full Name")

    def test_email_field_generation(self):
        """Test generating email field."""
        schema = {
            "properties": {
                "email": {"type": "string", "format": "email", "title": "Email"}
            }
        }

        form_type = FormType.objects.create(name="Email Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        from django import forms

        self.assertIsInstance(form.fields["email"], forms.EmailField)

    def test_textarea_field_generation(self):
        """Test generating textarea for long strings."""
        schema = {
            "properties": {
                "description": {
                    "type": "string",
                    "maxLength": 500,
                    "title": "Description",
                }
            }
        }

        form_type = FormType.objects.create(name="Textarea Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        from django import forms

        self.assertIsInstance(form.fields["description"].widget, forms.Textarea)

    def test_number_field_generation(self):
        """Test generating number field."""
        schema = {"properties": {"amount": {"type": "number", "title": "Amount"}}}

        form_type = FormType.objects.create(name="Number Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        from django import forms

        self.assertIsInstance(form.fields["amount"], forms.DecimalField)

    def test_integer_field_generation(self):
        """Test generating integer field."""
        schema = {"properties": {"count": {"type": "integer", "title": "Count"}}}

        form_type = FormType.objects.create(name="Integer Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        from django import forms

        self.assertIsInstance(form.fields["count"], forms.DecimalField)

    def test_boolean_field_generation(self):
        """Test generating boolean field."""
        schema = {"properties": {"agreed": {"type": "boolean", "title": "I Agree"}}}

        form_type = FormType.objects.create(name="Boolean Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        from django import forms

        self.assertIsInstance(form.fields["agreed"], forms.BooleanField)

    def test_array_choice_field_generation(self):
        """Test generating choice field from array."""
        schema = {
            "properties": {
                "category": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["option1", "option2", "option3"],
                    },
                    "title": "Category",
                }
            }
        }

        form_type = FormType.objects.create(name="Choice Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        from django import forms

        self.assertIsInstance(form.fields["category"], forms.ChoiceField)
        self.assertEqual(len(form.fields["category"].choices), 3)

    def test_array_without_enum(self):
        """Test generating array field without enum."""
        schema = {
            "properties": {
                "items": {
                    "type": "array",
                    "items": {"type": "string"},
                    "title": "Items",
                }
            }
        }

        form_type = FormType.objects.create(name="Array Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        # Should default to CharField
        from django import forms

        self.assertIsInstance(form.fields["items"], forms.CharField)

    def test_unknown_field_type_defaults_to_char(self):
        """Test unknown field type defaults to CharField."""
        schema = {"properties": {"custom": {"type": "unknown_type", "title": "Custom"}}}

        form_type = FormType.objects.create(name="Unknown Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        from django import forms

        self.assertIsInstance(form.fields["custom"], forms.CharField)

    def test_field_with_description(self):
        """Test field includes help_text from description."""
        schema = {
            "properties": {
                "field": {
                    "type": "string",
                    "title": "Field",
                    "description": "This is help text",
                }
            }
        }

        form_type = FormType.objects.create(name="Help Text Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        self.assertEqual(form.fields["field"].help_text, "This is help text")

    def test_field_without_title_uses_field_name(self):
        """Test field without title uses formatted field name."""
        schema = {"properties": {"first_name": {"type": "string"}}}

        form_type = FormType.objects.create(name="Auto Title Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        # Should convert first_name to "First Name"
        self.assertEqual(form.fields["first_name"].label, "First Name")

    def test_multiple_fields_mixed_types(self):
        """Test form with multiple fields of different types."""
        schema = {
            "properties": {
                "name": {"type": "string"},
                "age": {"type": "integer"},
                "subscribed": {"type": "boolean"},
                "email": {"type": "string", "format": "email"},
            },
            "required": ["name", "email"],
        }

        form_type = FormType.objects.create(name="Mixed Form", schema=schema)

        form = DynamicFormFromSchema(form_type)

        self.assertEqual(len(form.fields), 4)
        self.assertTrue(form.fields["name"].required)
        self.assertTrue(form.fields["email"].required)
        self.assertFalse(form.fields["age"].required)
        self.assertFalse(form.fields["subscribed"].required)

    def test_form_with_empty_schema(self):
        """Test form with empty schema."""
        form_type = FormType.objects.create(name="Empty Form", schema={})

        form = DynamicFormFromSchema(form_type)

        self.assertEqual(len(form.fields), 0)

    def test_form_with_no_properties(self):
        """Test form with schema but no properties."""
        form_type = FormType.objects.create(
            name="No Props Form", schema={"required": []}
        )

        form = DynamicFormFromSchema(form_type)

        self.assertEqual(len(form.fields), 0)
