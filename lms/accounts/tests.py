from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.messages import get_messages
from django.db import transaction, IntegrityError
from accounts.models import Employee
from accounts.views import hash_password
from datetime import date
from accounts.models import PasswordPolicy
from unittest.mock import patch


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
    def test_login_success(self, mock_is_logged_in_elsewhere):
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
        self.assertIn("Invalid email or password", messages)

    def test_login_message_displayed(self):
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


    def test_multiple_logins_denied(self):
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
