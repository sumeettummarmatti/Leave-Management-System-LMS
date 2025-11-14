from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.messages import get_messages
from django.db import transaction, IntegrityError
from django.conf import settings
from accounts.models import Employee
from accounts.views import hash_password
from datetime import date
from accounts.models import PasswordPolicy
from unittest.mock import patch
from django.http import HttpResponse
from django.contrib import messages
from accounts.lockout_policy import ACTIVE_LOCKOUT_POLICY, AccountLockoutPolicy
from accounts.lockout_helpers import (
    check_account_lockout,
    record_failed_attempt,
    clear_failed_attempts,
    get_remaining_attempts,
)
from accounts.utils import mark_user_logged_in, is_user_logged_in_elsewhere
from django.contrib.auth.models import User
import time


class EmployeeModelTests(TestCase):
    def test_str_method_returns_name(self):
        emp = Employee(emp_name="Alice", email="alice@example.com", password="hashedpass")  # nosec B106
        self.assertEqual(str(emp), "Alice")

    def test_hash_password_consistency(self):
        hashed1 = hash_password("mypassword")
        hashed2 = hash_password("mypassword")
        self.assertEqual(hashed1, hashed2)
        self.assertNotEqual(hashed1, "mypassword")


class AccountsViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.password_plain = "secret123"
        self.employee = Employee.objects.create(
            emp_name="Test User",
            email="user@example.com",
            password=hash_password(self.password_plain),
            dept_id=1,
            role_id=2,
            joining_date=date.today()
        )
        

    # -------------------- Registration tests --------------------
    def test_register_page_loads(self):
        response = self.client.get(reverse("register"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "register.html")

    def test_register_password_mismatch(self):
        response = self.client.post(reverse("register"), {
            "emp_name": "New User",
            "email": "new@example.com",
            "password": "123",
            "confirm_password": "456"
        })
        messages = [m.message for m in get_messages(response.wsgi_request)]
        self.assertIn("Passwords do not match", messages)

    def test_register_fails_policy_min_length(self):
        short_password = "A"
        response = self.client.post(reverse("register"), {
            "emp_name": "Short Password",
            "email": "policyfail@example.com",
            "password": short_password,
            "confirm_password": short_password
        })
        self.assertEqual(response.status_code, 302)  # redirect instead of 200
        messages = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("Password validation failed" in msg for msg in messages))


    
    
    # -------------------- Login tests --------------------
    @patch('accounts.views.is_user_logged_in_elsewhere', return_value=False)
    @patch('accounts.views.check_account_lockout', return_value=(False, 0))
    def test_login_success(self, mock_lockout, mock_is_logged_in_elsewhere):
        response = self.client.post(reverse("login"), {
            "email": self.employee.email,
            "password": self.password_plain
        })  # follow the redirect to home

        # Now grab the session from the client after following redirects
        session = self.client.session

        # Should redirect to home
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse("home"))
        self.assertIn("employee_id", session)
        self.assertEqual(session["employee_id"], self.employee.emp_id)



    def test_login_invalid_credentials(self):
        response = self.client.post(reverse("login"), {
            "email": self.employee.email,
            "password": "wrongpass"
        })
        messages = [m.message for m in get_messages(response.wsgi_request)]
        # Message now includes remaining attempts info
        self.assertTrue(any("Invalid email or password" in msg for msg in messages))

    @patch('accounts.views.is_user_logged_in_elsewhere', return_value=False)
    @patch('accounts.views.check_account_lockout', return_value=(False, 0))
    def test_login_message_displayed(self, mock_lockout, mock_is_logged_in):
        response = self.client.post(reverse("login"), {
            "email": self.employee.email,
            "password": self.password_plain
        }, follow=True)
        messages = [m.message for m in get_messages(response.wsgi_request)]
        self.assertIn(f"Welcome, {self.employee.emp_name}!", messages)

    # -------------------- Logout tests --------------------
    def test_logout_clears_session(self):
        session = self.client.session
        session["employee_id"] = self.employee.emp_id
        session.save()
        response = self.client.get(reverse("logout"))
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("employee_id", self.client.session)

    def test_logout_message_displayed(self):
        session = self.client.session
        session["employee_id"] = self.employee.emp_id
        session.save()
        response = self.client.get(reverse("logout"), follow=True)
        messages = [m.message for m in get_messages(response.wsgi_request)]
        self.assertIn("You have been logged out.", messages)

    # -------------------- Home page tests --------------------
    def test_home_redirects_if_not_logged_in(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse("login"))

    def test_home_loads_when_logged_in(self):
        session = self.client.session
        session["employee_id"] = self.employee.emp_id
        session["employee_name"] = self.employee.emp_name
        session["role_id"] = self.employee.role_id
        session.save()
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "home.html")
        self.assertContains(response, self.employee.emp_name)


    @patch('accounts.views.check_account_lockout', return_value=(False, 0))
    def test_multiple_logins_denied(self, mock_lockout):
        """Ensure that the same user cannot log in twice concurrently."""
        # First login should succeed
        response1 = self.client.post(reverse("login"), {
            "email": self.employee.email,
            "password": self.password_plain
        })
        self.assertEqual(response1.status_code, 302)
        self.assertIn("employee_id", self.client.session)

        # Simulate another client (like a second browser)
        second_client = Client()
        response2 = second_client.post(reverse("login"), {
            "email": self.employee.email,
            "password": self.password_plain
        }, follow=True)

        # Expect denial of second login
        messages = [m.message for m in get_messages(response2.wsgi_request)]
        self.assertTrue(any("already logged in" in msg.lower() for msg in messages))

        # Ensure the second session did NOT set employee_id
        self.assertNotIn("employee_id", second_client.session)

# -------------------- Account Lockout: Helpers --------------------
class LockoutHelpersTests(TestCase):
    def setUp(self):
        self._original_policy = AccountLockoutPolicy(
            max_failed_attempts=ACTIVE_LOCKOUT_POLICY.max_failed_attempts,
            lockout_duration_minutes=ACTIVE_LOCKOUT_POLICY.lockout_duration_minutes,
        )
        ACTIVE_LOCKOUT_POLICY.max_failed_attempts = 3
        ACTIVE_LOCKOUT_POLICY.lockout_duration_minutes = 1
        self.email = "lockout-user@example.com"

    def tearDown(self):
        ACTIVE_LOCKOUT_POLICY.max_failed_attempts = self._original_policy.max_failed_attempts
        ACTIVE_LOCKOUT_POLICY.lockout_duration_minutes = self._original_policy.lockout_duration_minutes
        clear_failed_attempts(self.email)

    def test_policy_defaults_and_mutation(self):
        policy = AccountLockoutPolicy()
        self.assertEqual(policy.max_failed_attempts, 5)
        self.assertEqual(policy.lockout_duration_minutes, 2)
        policy.max_failed_attempts = 7
        policy.lockout_duration_minutes = 15
        self.assertEqual(policy.max_failed_attempts, 7)
        self.assertEqual(policy.lockout_duration_minutes, 15)

    def test_record_failed_attempt_increments_and_locks_at_threshold(self):
        is_locked, remaining = check_account_lockout(self.email)
        self.assertFalse(is_locked)
        self.assertEqual(remaining, 0)
        self.assertEqual(get_remaining_attempts(self.email), 3)

        record_failed_attempt(self.email)
        self.assertEqual(get_remaining_attempts(self.email), 2)
        self.assertFalse(check_account_lockout(self.email)[0])

        record_failed_attempt(self.email)
        self.assertEqual(get_remaining_attempts(self.email), 1)
        self.assertFalse(check_account_lockout(self.email)[0])

        record_failed_attempt(self.email)
        self.assertEqual(get_remaining_attempts(self.email), 0)
        is_locked, minutes_left = check_account_lockout(self.email)
        self.assertTrue(is_locked)
        self.assertGreaterEqual(minutes_left, 1)

    def test_clear_failed_attempts_resets_state(self):
        record_failed_attempt(self.email)
        record_failed_attempt(self.email)
        self.assertEqual(get_remaining_attempts(self.email), 1)

        clear_failed_attempts(self.email)
        is_locked, remaining = check_account_lockout(self.email)
        self.assertFalse(is_locked)
        self.assertEqual(remaining, 0)
        self.assertEqual(get_remaining_attempts(self.email), ACTIVE_LOCKOUT_POLICY.max_failed_attempts)

    def test_lockout_clears_cached_login(self):
        ACTIVE_LOCKOUT_POLICY.max_failed_attempts = 1
        mark_user_logged_in(self.email, "dummy-session-key")
        self.assertTrue(is_user_logged_in_elsewhere(self.email))

        record_failed_attempt(self.email)

        self.assertFalse(is_user_logged_in_elsewhere(self.email))

    def test_lockout_expires_after_duration(self):
        # Use uniform default duration of 2 minutes and simulate time progression
        from datetime import timedelta
        from django.utils import timezone as django_timezone
        start = django_timezone.now()

        ACTIVE_LOCKOUT_POLICY.max_failed_attempts = 1
        ACTIVE_LOCKOUT_POLICY.lockout_duration_minutes = 2

        # First, create lock at t = start
        from unittest.mock import patch
        with patch("accounts.lockout_helpers.timezone") as mock_tz:
            mock_tz.now.return_value = start
            # record failed attempt to trigger lock
            record_failed_attempt(self.email)

            # At start + 1 minute, still locked
            mock_tz.now.return_value = start + timedelta(minutes=1)
            is_locked_mid, _ = check_account_lockout(self.email)
            self.assertTrue(is_locked_mid)

            # After 2 minutes (+1s), unlocked
            mock_tz.now.return_value = start + timedelta(minutes=2, seconds=1)
            is_locked_end, remaining = check_account_lockout(self.email)
            self.assertFalse(is_locked_end)
            self.assertEqual(remaining, 0)


# -------------------- Account Lockout: Admin Configuration View --------------------
class LockoutConfigurationViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.hr = Employee.objects.create(
            emp_name="HR Admin",
            email="hr@example.com",
            password=hash_password("strongpass"),
            dept_id=5,
            role_id=4,
            joining_date=date.today(),
        )
        self.user = Employee.objects.create(
            emp_name="Regular User",
            email="regular@example.com",
            password=hash_password("regularpass"),
            dept_id=1,
            role_id=2,
            joining_date=date.today(),
        )

    def _login_as(self, employee):
        session = self.client.session
        session["employee_id"] = employee.emp_id
        session["employee_name"] = employee.emp_name
        session["role_id"] = employee.role_id
        session.save()

    def test_redirect_if_not_logged_in(self):
        response = self.client.get(reverse("configure_account_lockout"))
        self.assertEqual(response.status_code, 302)

    def test_access_denied_for_non_hr(self):
        self._login_as(self.user)
        response = self.client.get(reverse("configure_account_lockout"), follow=True)
        msgs = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("Access denied. Only HR" in m for m in msgs))

    @patch("accounts.lockout_views.render", side_effect=lambda req, tpl, ctx: HttpResponse("OK"))
    def test_get_as_hr_shows_current_values(self, _render):
        self._login_as(self.hr)
        response = self.client.get(reverse("configure_account_lockout"))
        self.assertEqual(response.status_code, 200)

    @patch("accounts.lockout_views.render", side_effect=lambda req, tpl, ctx: HttpResponse("OK"))
    def test_post_invalid_values_shows_errors(self, _render):
        self._login_as(self.hr)
        response = self.client.post(reverse("configure_account_lockout"), {
            "max_failed_attempts": "0",
            "lockout_duration_minutes": "10",
        }, follow=True)
        msgs = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("at least 1" in m for m in msgs))

        response = self.client.post(reverse("configure_account_lockout"), {
            "max_failed_attempts": "3",
            "lockout_duration_minutes": "0",
        }, follow=True)
        msgs = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("at least 1 minute" in m for m in msgs))

    def test_post_valid_values_updates_policy(self):
        self._login_as(self.hr)
        response = self.client.post(reverse("configure_account_lockout"), {
            "max_failed_attempts": "6",
            "lockout_duration_minutes": "12",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ACTIVE_LOCKOUT_POLICY.max_failed_attempts, 6)
        self.assertEqual(ACTIVE_LOCKOUT_POLICY.lockout_duration_minutes, 12)


class SessionTimeoutConfigurationViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self._original_timeout = settings.SESSION_COOKIE_AGE
        self.hr = Employee.objects.create(
            emp_name="HR Admin",
            email="hr-session@example.com",
            password=hash_password("strongpass"),
            dept_id=5,
            role_id=4,
            joining_date=date.today(),
        )
        self.user = Employee.objects.create(
            emp_name="Regular User",
            email="regular-session@example.com",
            password=hash_password("regularpass"),
            dept_id=1,
            role_id=2,
            joining_date=date.today(),
        )

    def tearDown(self):
        settings.SESSION_COOKIE_AGE = self._original_timeout

    def _login_as(self, employee):
        session = self.client.session
        session["employee_id"] = employee.emp_id
        session["employee_name"] = employee.emp_name
        session["role_id"] = employee.role_id
        session.save()

    def test_redirect_if_not_logged_in(self):
        response = self.client.get(reverse("configure_session_timeout"))
        self.assertEqual(response.status_code, 302)

    def test_access_denied_for_non_hr(self):
        self._login_as(self.user)
        response = self.client.get(reverse("configure_session_timeout"), follow=True)
        msgs = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("Access denied" in m for m in msgs))

    @patch("accounts.session_views.render")
    def test_get_as_hr_shows_current_timeout(self, mock_render):
        mock_render.return_value = HttpResponse("OK")
        settings.SESSION_COOKIE_AGE = 1800
        self._login_as(self.hr)

        response = self.client.get(reverse("configure_session_timeout"))

        self.assertEqual(response.status_code, 200)
        mock_render.assert_called_once()
        _, _, context = mock_render.call_args[0]
        self.assertEqual(context["current_timeout_minutes"], 30)
        self.assertEqual(context["emp_name"], self.hr.emp_name)

    @patch("accounts.session_views.render", side_effect=lambda req, tpl, ctx: HttpResponse("OK"))
    def test_post_invalid_timeout_shows_error(self, _render):
        self._login_as(self.hr)

        response = self.client.post(reverse("configure_session_timeout"), {
            "timeout_minutes": "0",
        }, follow=True)
        msgs = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("Timeout must be a positive integer" in m for m in msgs))

        response = self.client.post(reverse("configure_session_timeout"), {
            "timeout_minutes": "abc",
        }, follow=True)
        msgs = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("Timeout must be a positive integer" in m for m in msgs))

    def test_post_valid_timeout_updates_setting(self):
        self._login_as(self.hr)

        response = self.client.post(reverse("configure_session_timeout"), {
            "timeout_minutes": "2",
        })

        self.assertEqual(response.status_code, 302)
        self.assertEqual(settings.SESSION_COOKIE_AGE, 120)
        session = self.client.session
        self.assertEqual(session.get_expiry_age(), 120)


class AdminUserCreationTests(TestCase):
    """TC-Admin-01: Test creating a user through admin panel and verifying login"""
    def setUp(self):
        self.client = Client()
        # Create a superuser to simulate admin access
        self.admin_user = User.objects.create_superuser(
            username='admin',
            email='admin@example.com',
            password='adminpass123'  # nosec B106
        )
        
    @patch('accounts.views.is_user_logged_in_elsewhere', return_value=False)
    @patch('accounts.views.check_account_lockout', return_value=(False, 0))
    def test_tc_admin_01_create_user_and_login(self, mock_lockout, mock_is_logged_in_elsewhere):
        """TC-Admin-01: Test that admin can create user and user can log in"""
        # Simulate admin creating a new employee through Django admin
        # In real scenario, admin would use Django admin interface
        new_employee = Employee.objects.create(
            emp_name='New Admin User',
            email='newadmin@example.com',
            password=hash_password('newpass123'),  # nosec B106
            dept_id=1,
            role_id=1,
            joining_date=date.today()
        )
        
        # Verify employee was created
        self.assertTrue(Employee.objects.filter(email='newadmin@example.com').exists())
        
        # Test that the new user can log in
        response = self.client.post(reverse("login"), {
            "email": 'newadmin@example.com',
            "password": 'newpass123'
        })
        
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse("home"))
        session = self.client.session
        self.assertIn("employee_id", session)
        self.assertEqual(session["employee_id"], new_employee.emp_id)
