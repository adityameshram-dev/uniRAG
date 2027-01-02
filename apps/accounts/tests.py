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


@override_settings(
    AUTH_RATE_LIMIT_ENABLED=True,
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS=3,
    LOGIN_RATE_LIMIT_WINDOW_SECONDS=60,
    PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS=2,
    PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS=60,
)
class AuthRateLimitTests(TestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.user = get_user_model().objects.create_user(
            username="ratelimituser",
            email="ratelimit@example.com",
            password="strongpass123",
        )

    def tearDown(self):
        from django.core.cache import cache

        cache.clear()

    def test_normal_login_and_unauthenticated_access(self):
        unauth = self.client.get(reverse("workspace"))
        self.assertEqual(unauth.status_code, 302)

        login_resp = self.client.post(
            reverse("login"),
            {
                "form_type": "login",
                "email": "ratelimit@example.com",
                "password": "strongpass123",
            },
        )
        self.assertRedirects(login_resp, reverse("workspace"))

    def test_repeated_failed_logins_return_429_with_retry_after(self):
        for _ in range(3):
            resp = self.client.post(
                reverse("login"),
                {
                    "form_type": "login",
                    "email": "ratelimit@example.com",
                    "password": "wrongpassword",
                },
            )
            self.assertEqual(resp.status_code, 200)

        blocked = self.client.post(
            reverse("login"),
            {
                "form_type": "login",
                "email": "ratelimit@example.com",
                "password": "strongpass123",
            },
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Retry-After", blocked)
        self.assertGreaterEqual(int(blocked["Retry-After"]), 1)

    def test_login_allowed_again_after_rate_limit_window_expires(self):
        import time

        now = time.time()
        with patch("apps.accounts.rate_limit.time.time", return_value=now):
            for _ in range(3):
                self.client.post(
                    reverse("login"),
                    {
                        "form_type": "login",
                        "email": "ratelimit@example.com",
                        "password": "wrongpassword",
                    },
                )
            blocked = self.client.post(
                reverse("login"),
                {
                    "form_type": "login",
                    "email": "ratelimit@example.com",
                    "password": "strongpass123",
                },
            )
            self.assertEqual(blocked.status_code, 429)

        with patch("apps.accounts.rate_limit.time.time", return_value=now + 61):
            recovered = self.client.post(
                reverse("login"),
                {
                    "form_type": "login",
                    "email": "ratelimit@example.com",
                    "password": "strongpass123",
                },
            )
            self.assertRedirects(recovered, reverse("workspace"))

    def test_password_reset_prevents_user_enumeration_and_rate_limits(self):
        with patch("apps.accounts.views.send_mail") as mock_send_mail:
            existing_resp = self.client.post(
                reverse("forgot"),
                {"email": "ratelimit@example.com"},
            )
            missing_resp = self.client.post(
                reverse("forgot"),
                {"email": "nobody@example.com"},
            )

            self.assertEqual(existing_resp.status_code, 200)
            self.assertEqual(missing_resp.status_code, 200)
            self.assertEqual(
                existing_resp.context["message"],
                missing_resp.context["message"],
            )
            self.assertEqual(mock_send_mail.call_count, 1)

            blocked = self.client.post(
                reverse("forgot"),
                {"email": "ratelimit@example.com"},
            )
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("Retry-After", blocked)
            self.assertEqual(mock_send_mail.call_count, 1)

    def test_concurrent_failed_login_attempts_respect_rate_limit(self):
        from concurrent.futures import ThreadPoolExecutor
        from apps.accounts.rate_limit import consume_attempt, make_rate_limit_key

        rules = [(make_rate_limit_key("login_ident", "10.0.0.42", "ratelimit@example.com"), 3, 60)]

        def attempt(_):
            blocked, _retry = consume_attempt(rules)
            return blocked

        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(attempt, range(12)))

        self.assertEqual(results.count(False), 3)
        self.assertEqual(results.count(True), 9)

    def test_auth_view_concurrent_logins_do_not_bypass_limit(self):
        import threading
        from django.test import RequestFactory
        from apps.accounts.views import auth_view

        barrier = threading.Barrier(5)
        state = {"auth_calls": 0}
        auth_lock = threading.Lock()
        statuses = []
        status_lock = threading.Lock()

        fake_user = type("U", (), {"username": "ratelimituser"})()

        def slow_auth(request, username=None, password=None):
            with auth_lock:
                state["auth_calls"] += 1
            try:
                barrier.wait(timeout=2)
            except Exception:
                pass
            return None

        class FakeQS:
            def first(self):
                return fake_user

        def attempt():
            req = RequestFactory().post(
                reverse("login"),
                {
                    "form_type": "login",
                    "email": "ratelimit@example.com",
                    "password": "wrongpassword",
                },
                REMOTE_ADDR="10.0.0.77",
            )
            req.user = type("Anon", (), {"is_authenticated": False})()
            resp = auth_view(req)
            with status_lock:
                statuses.append(resp.status_code)

        with (
            patch("apps.accounts.views.get_user_model") as mock_gum,
            patch("apps.accounts.views.authenticate", side_effect=slow_auth),
        ):
            mock_gum.return_value.objects.filter.return_value = FakeQS()
            threads = [threading.Thread(target=attempt) for _ in range(5)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        self.assertEqual(state["auth_calls"], 3)
        self.assertEqual(statuses.count(200), 3)
        self.assertEqual(statuses.count(429), 2)

    def test_successful_login_clears_ident_and_refunds_ip_bucket(self):
        # 2 failed attempts followed by 1 successful login must not exhaust the limit.
        for _ in range(2):
            fail = self.client.post(
                reverse("login"),
                {
                    "form_type": "login",
                    "email": "ratelimit@example.com",
                    "password": "wrongpassword",
                },
            )
            self.assertEqual(fail.status_code, 200)

        ok = self.client.post(
            reverse("login"),
            {
                "form_type": "login",
                "email": "ratelimit@example.com",
                "password": "strongpass123",
            },
        )
        self.assertRedirects(ok, reverse("workspace"))
        self.client.logout()

        # After a clean login, user still gets full fresh failed-attempt budget.
        for _ in range(3):
            fail_again = self.client.post(
                reverse("login"),
                {
                    "form_type": "login",
                    "email": "ratelimit@example.com",
                    "password": "wrongpassword",
                },
            )
            self.assertEqual(fail_again.status_code, 200)

        blocked = self.client.post(
            reverse("login"),
            {
                "form_type": "login",
                "email": "ratelimit@example.com",
                "password": "wrongpassword",
            },
        )
        self.assertEqual(blocked.status_code, 429)

    def test_reset_password_post_is_rate_limited(self):
        from django.contrib.auth.tokens import PasswordResetTokenGenerator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode

        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = PasswordResetTokenGenerator().make_token(self.user)
        url = reverse("reset", kwargs={"uidb64": uid, "token": token})

        for _ in range(2):
            resp = self.client.post(url, {"password": "a", "confirmPassword": "b"})
            self.assertEqual(resp.status_code, 200)

        blocked = self.client.post(url, {"password": "a", "confirmPassword": "b"})
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Retry-After", blocked)

    def test_reset_password_post_rate_limits_invalid_tokens(self):
        url = reverse("reset", kwargs={"uidb64": "invalid-uid", "token": "bad-token"})
        for _ in range(2):
            resp = self.client.post(url, {"password": "a", "confirmPassword": "a"})
            self.assertEqual(resp.status_code, 200)

        blocked = self.client.post(url, {"password": "a", "confirmPassword": "a"})
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Retry-After", blocked)

    def test_auth_view_concurrent_mixed_success_and_failure_logins(self):
        import threading
        from django.test import RequestFactory
        from apps.accounts.rate_limit import make_rate_limit_key
        from apps.accounts.views import auth_view
        from django.core.cache import cache

        barrier = threading.Barrier(4)
        results = []
        lock = threading.Lock()
        fake_user = type("U", (), {"username": "ratelimituser"})()

        def fake_auth(request, username=None, password=None):
            try:
                barrier.wait(timeout=2)
            except Exception:
                pass
            if password == "strongpass123":
                return fake_user
            return None

        class FakeQS:
            def first(self):
                return fake_user

        def attempt(password):
            req = RequestFactory().post(
                reverse("login"),
                {
                    "form_type": "login",
                    "email": "ratelimit@example.com",
                    "password": password,
                },
                REMOTE_ADDR="10.0.0.88",
            )
            req.user = type("Anon", (), {"is_authenticated": False})()
            resp = auth_view(req)
            with lock:
                results.append((password == "strongpass123", resp.status_code))

        with (
            patch("apps.accounts.views.get_user_model") as mock_gum,
            patch("apps.accounts.views.authenticate", side_effect=fake_auth),
            patch("apps.accounts.views.login"),
        ):
            mock_gum.return_value.objects.filter.return_value = FakeQS()
            threads = [
                threading.Thread(target=attempt, args=("wrong1",)),
                threading.Thread(target=attempt, args=("wrong2",)),
                threading.Thread(target=attempt, args=("wrong3",)),
                threading.Thread(target=attempt, args=("strongpass123",)),
            ]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        statuses = [code for _, code in results]
        # max_attempts=3: exactly 3 slots reserved, 1 request must be 429.
        self.assertEqual(statuses.count(429), 1, results)
        # Ensure ip_key never goes negative after refund.
        ip_key = make_rate_limit_key("login_ip", "10.0.0.88")
        entry = cache.get(ip_key)
        if entry is not None:
            self.assertGreaterEqual(entry["count"], 1)

    def test_signup_validation_errors(self):
        # Missing fields
        r1 = self.client.post(reverse("login"), {"form_type": "signup", "username": "u"})
        self.assertEqual(r1.status_code, 200)
        self.assertIn("fill in all fields", r1.context["message"].lower())

        # Password mismatch
        r2 = self.client.post(
            reverse("login"),
            {
                "form_type": "signup",
                "fullname": "Test User",
                "username": "newu",
                "email": "newu@example.com",
                "password": "password123",
                "confirmPassword": "different123",
            },
        )
        self.assertIn("do not match", r2.context["message"].lower())

        # Duplicate username
        r3 = self.client.post(
            reverse("login"),
            {
                "form_type": "signup",
                "fullname": "Test User",
                "username": "ratelimituser",
                "email": "unique@example.com",
                "password": "password123",
                "confirmPassword": "password123",
            },
        )
        self.assertIn("already taken", r3.context["message"].lower())

        # Duplicate email
        r4 = self.client.post(
            reverse("login"),
            {
                "form_type": "signup",
                "fullname": "Test User",
                "username": "uniqueuser",
                "email": "RATELIMIT@example.com",
                "password": "password123",
                "confirmPassword": "password123",
            },
        )
        self.assertIn("already exists", r4.context["message"].lower())

    def test_rate_limit_disabled_and_expired_refund(self):
        import time
        from django.core.cache import cache
        from apps.accounts.rate_limit import consume_attempt, make_rate_limit_key, refund_attempt

        key = make_rate_limit_key("test_scope", "k")
        with override_settings(AUTH_RATE_LIMIT_ENABLED=False):
            self.assertEqual(consume_attempt([(key, 1, 60)]), (False, 0))
            refund_attempt([key])

        now = time.time()
        with patch("apps.accounts.rate_limit.time.time", return_value=now):
            self.assertEqual(consume_attempt([(key, 2, 10)]), (False, 0))
        with patch("apps.accounts.rate_limit.time.time", return_value=now + 20):
            refund_attempt([key])
        self.assertIsNone(cache.get(key))
