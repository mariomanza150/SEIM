"""Regression tests for TestUtils.create_test_user uniqueness helpers."""

from django.contrib.auth import get_user_model
from django.test import TestCase

from tests.utils import TestUtils

User = get_user_model()


class CreateTestUserUniquenessTests(TestCase):
    """Ensure default usernames/emails never collide on unique constraints."""

    def test_repeated_create_test_user_without_overrides_never_collides(self):
        users = [TestUtils.create_test_user() for _ in range(75)]

        usernames = [user.username for user in users]
        emails = [user.email for user in users]

        self.assertEqual(len(usernames), len(set(usernames)))
        self.assertEqual(len(emails), len(set(emails)))
        self.assertEqual(User.objects.filter(pk__in=[u.pk for u in users]).count(), 75)

    def test_explicit_username_and_email_overrides_are_preserved(self):
        user = TestUtils.create_test_user(
            username="explicit_user",
            email="explicit_user@example.com",
        )

        self.assertEqual(user.username, "explicit_user")
        self.assertEqual(user.email, "explicit_user@example.com")
        self.assertTrue(
            User.objects.filter(
                username="explicit_user",
                email="explicit_user@example.com",
            ).exists()
        )
