import os
import runpy
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase, override_settings
from django.urls import reverse


class AuthFlowTests(TestCase):
    def test_login_page_renders(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)

    def test_signup_creates_user_and_redirects_to_workspace(self):
        response = self.client.post(
            reverse('login'),
            {
                'form_type': 'signup',
                'fullname': 'Jane Doe',
                'username': 'janedoe',
                'email': 'jane@example.com',
                'password': 'strongpass123',
                'confirmPassword': 'strongpass123',
            },
        )

        self.assertRedirects(response, reverse('workspace'))
        self.assertTrue(get_user_model().objects.filter(email='jane@example.com').exists())

    def test_login_authenticates_existing_user(self):
        user = get_user_model().objects.create_user(
            username='demo',
            email='demo@example.com',
            password='strongpass123',
        )

        response = self.client.post(
            reverse('login'),
            {
                'form_type': 'login',
                'email': 'demo@example.com',
                'password': 'strongpass123',
            },
        )

        self.assertRedirects(response, reverse('workspace'))
        self.assertTrue(response.wsgi_request.user.is_authenticated)


class SecuritySettingsTests(TestCase):
    SETTINGS_PATH = Path(django_settings.BASE_DIR) / "uniRAG" / "settings.py"

    def _load_settings(self, env_overrides):
        clean_env = {
            key: value
            for key, value in os.environ.items()
            if key
            not in {
                "DJANGO_SECRET_KEY",
                "SECRET_KEY",
                "DJANGO_DEBUG",
                "DJANGO_ALLOWED_HOSTS",
                "DB_NAME",
                "DB_USER",
                "DB_PASSWORD",
                "DB_HOST",
                "DB_PORT",
                "UNIRAG_DESKTOP",
            }
        }
        clean_env.update(env_overrides)
        with (
            patch.dict(os.environ, clean_env, clear=True),
            patch("dotenv.load_dotenv", return_value=False),
        ):
            return runpy.run_path(str(self.SETTINGS_PATH))

    def test_settings_source_has_no_hardcoded_secrets_or_db_password(self):
        source = self.SETTINGS_PATH.read_text(encoding="utf-8")
        self.assertNotIn("django-insecure-", source)
        self.assertNotIn("root@2026", source)

    def test_settings_reads_secret_and_mysql_credentials_from_env(self):
        namespace = self._load_settings(
            {
                "UNIRAG_DESKTOP": "0",
                "DJANGO_SECRET_KEY": "env-test-secret-value-not-real-1234567890",
                "DJANGO_DEBUG": "false",
                "DJANGO_ALLOWED_HOSTS": "example.com, 127.0.0.1",
                "DB_NAME": "custom_db",
                "DB_USER": "custom_user",
                "DB_PASSWORD": "env-test-db-password",
                "DB_HOST": "db.internal",
                "DB_PORT": "3307",
            }
        )

        self.assertEqual(
            namespace["SECRET_KEY"],
            "env-test-secret-value-not-real-1234567890",
        )
        self.assertFalse(namespace["DEBUG"])
        self.assertEqual(namespace["ALLOWED_HOSTS"], ["example.com", "127.0.0.1"])
        default_db = namespace["DATABASES"]["default"]
        self.assertEqual(default_db["ENGINE"], "django.db.backends.mysql")
        self.assertEqual(default_db["NAME"], "custom_db")
        self.assertEqual(default_db["USER"], "custom_user")
        self.assertEqual(default_db["PASSWORD"], "env-test-db-password")
        self.assertEqual(default_db["HOST"], "db.internal")
        self.assertEqual(default_db["PORT"], "3307")

    def test_settings_requires_secret_key_when_debug_false_and_not_desktop(self):
        with self.assertRaises(ImproperlyConfigured):
            self._load_settings(
                {
                    "UNIRAG_DESKTOP": "0",
                    "DJANGO_DEBUG": "false",
                }
            )

    def test_settings_desktop_mode_persists_generated_secret_key(self):
        with tempfile.TemporaryDirectory() as tmp_local_app_data:
            first = self._load_settings(
                {
                    "UNIRAG_DESKTOP": "1",
                    "LOCALAPPDATA": tmp_local_app_data,
                }
            )
            second = self._load_settings(
                {
                    "UNIRAG_DESKTOP": "1",
                    "LOCALAPPDATA": tmp_local_app_data,
                }
            )

            key_file = Path(tmp_local_app_data) / "UniRAG" / "secret_key"
            self.assertTrue(key_file.exists())
            self.assertTrue(first["SECRET_KEY"])
            self.assertEqual(first["SECRET_KEY"], second["SECRET_KEY"])
            self.assertFalse(first["SECRET_KEY"].startswith("django-insecure-"))

    def test_settings_defaults_debug_false_outside_desktop_and_requires_secret(self):
        with self.assertRaises(ImproperlyConfigured):
            self._load_settings({"UNIRAG_DESKTOP": "0"})

    def test_settings_requires_db_password_when_debug_false_in_mysql_mode(self):
        with self.assertRaisesRegex(ImproperlyConfigured, "DB_PASSWORD"):
            self._load_settings(
                {
                    "UNIRAG_DESKTOP": "0",
                    "DJANGO_DEBUG": "false",
                    "DJANGO_SECRET_KEY": "env-test-secret-value-not-real-1234567890",
                    "DB_NAME": "test_db",
                    "DB_USER": "test_user",
                    "DB_HOST": "localhost",
                    "DB_PORT": "3306",
                }
            )

    def test_settings_loads_dotenv_from_base_dir_outside_cwd(self):
        expected_env_path = Path(django_settings.BASE_DIR) / ".env"
        with (
            tempfile.TemporaryDirectory() as other_cwd,
            patch("dotenv.load_dotenv", return_value=False) as mock_load_dotenv,
            patch.dict(
                os.environ,
                {
                    "UNIRAG_DESKTOP": "0",
                    "DJANGO_DEBUG": "true",
                    "DJANGO_SECRET_KEY": "env-test-secret-value-not-real-1234567890",
                    "DB_NAME": "test_db",
                    "DB_USER": "test_user",
                    "DB_PASSWORD": "env-test-db-password",
                    "DB_HOST": "localhost",
                    "DB_PORT": "3306",
                },
                clear=True,
            ),
        ):
            original_cwd = Path.cwd()
            try:
                os.chdir(other_cwd)
                runpy.run_path(str(self.SETTINGS_PATH))
            finally:
                os.chdir(original_cwd)

        mock_load_dotenv.assert_called_once_with(expected_env_path)

    def test_settings_warns_when_desktop_secret_key_cannot_be_persisted(self):
        with (
            tempfile.TemporaryDirectory() as tmp_local_app_data,
            patch("pathlib.Path.write_text", side_effect=OSError("disk full")),
            self.assertLogs("uniRAG.settings", level="WARNING") as logs,
        ):
            namespace = self._load_settings(
                {
                    "UNIRAG_DESKTOP": "1",
                    "LOCALAPPDATA": tmp_local_app_data,
                }
            )

        self.assertTrue(namespace["SECRET_KEY"])
        self.assertTrue(
            any("secret_key" in message or "ephemeral" in message for message in logs.output)
        )


class PasswordResetLinkTests(TestCase):
    def test_forgot_password_builds_reset_link_from_request_host_and_port(self):
        get_user_model().objects.create_user(
            username="resetuser",
            email="resetuser@example.com",
            password="strongpass123",
        )

        with (
            override_settings(ALLOWED_HOSTS=["localhost", "127.0.0.1"]),
            patch("apps.accounts.views.send_mail") as mock_send_mail,
        ):
            response = self.client.post(
                reverse("forgot"),
                {"email": "resetuser@example.com"},
                HTTP_HOST="localhost:54321",
            )

        self.assertEqual(response.status_code, 200)
        mock_send_mail.assert_called_once()
        message = mock_send_mail.call_args.kwargs["message"]
        self.assertIn("http://localhost:54321/reset-password/", message)
        self.assertNotIn("http://127.0.0.1:8000/", message)
