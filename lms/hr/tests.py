# lms/hr/tests.py
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.messages import get_messages
from datetime import date
from accounts.models import Employee
from leave_management.models import LeaveType, LeaveRequest
from django.utils import timezone
from accounts.models import PasswordPolicy

# --- FIX 1: ADD THIS IMPORT (fixes NameError) ---
from accounts.password_policy_defaults import ACTIVE_PASSWORD_POLICY
# --- IMPORT FOR METRICS TEST ---
from manager_dashboard.models import Department, Role


# In views, don't save to DB, just use ACTIVE_PASSWORD_POLICY
policy = PasswordPolicy(
    min_length=8,
    require_uppercase=True,
    require_lowercase=True,
    require_digit=True,
    require_special=False
)

class HRViewTests(TestCase):
    def setUp(self):
        # Create HR employee
        self.dept_hr = Department.objects.create(dept_id=5, dept_name="Human Resources")
        self.dept_eng = Department.objects.create(dept_id=1, dept_name="Engineering")
        self.hr = Employee.objects.create(
            emp_id=100,
            emp_name="HR User",
            email="hr@example.com",
            password="hashed",  # assuming hash not important for tests
            dept_id=5,
            role_id=4,  # HR
            joining_date=date.today()
        )

        # Create a manager
        self.manager = Employee.objects.create(
            emp_id=101,
            emp_name="Manager User",
            email="manager@example.com",
            password="hashed",
            dept_id=1,
            role_id=2,  # Manager
            joining_date=date.today()
        )

        # Create LeaveType for Manager role
        self.leave_type = LeaveType.objects.create(
            leave_name="Annual Leave",
            max_days=5,
            role_id=2
        )

        # Create a pending leave request from manager
        self.leave_request = LeaveRequest.objects.create(
            employee=self.manager,
            leave_type=self.leave_type,
            start_date=date.today(),
            end_date=date.today(),
            reason="Vacation"
        )

        # Set up client and session
        self.client = Client()
        session = self.client.session
        session['employee_id'] = self.hr.emp_id
        session.save()

    def test_hr_dashboard_accessible(self):
        response = self.client.get(reverse("hr_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.hr.emp_name)

    def test_hr_leave_requests_view(self):
        response = self.client.get(reverse("hr_leave_requests"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.manager.emp_name)

    def test_hr_can_approve_leave_request(self):
        response = self.client.post(
            reverse("hr_approve_leave", args=[self.leave_request.leave_id]),
            {"comment": "Approved by HR"}
        )
        self.leave_request.refresh_from_db()
        self.assertEqual(self.leave_request.status, "Approved")
        self.assertEqual(self.leave_request.manager_comment, "Approved by HR")

    def test_hr_can_reject_leave_request(self):
        response = self.client.post(
            reverse("hr_reject_leave", args=[self.leave_request.leave_id]),
            {"comment": "Rejected by HR"}
        )
        self.leave_request.refresh_from_db()
        self.assertEqual(self.leave_request.status, "Rejected")
        self.assertEqual(self.leave_request.manager_comment, "Rejected by HR")

    def test_hr_set_leave_quota_view_get(self):
        response = self.client.get(reverse("hr_set_leave_quota"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.leave_type.leave_name)

    def test_hr_can_update_leave_quota(self):
        response = self.client.post(reverse("hr_set_leave_quota"), {
            f"leave_{self.leave_type.role_id}_{self.leave_type.leave_type_id}": 10
        })
        self.leave_type.refresh_from_db()
        self.assertEqual(self.leave_type.max_days, 10)

    def test_non_hr_access_denied_dashboard(self):
        # Log in as a manager
        session = self.client.session
        session['employee_id'] = self.manager.emp_id
        session.save()

        response = self.client.get(reverse("hr_dashboard"))
        self.assertEqual(response.status_code, 302)  # Redirect
        self.assertIn('/home/', response.url)

    def test_non_hr_access_denied_leave_requests(self):
        # Log in as a manager
        session = self.client.session
        session['employee_id'] = self.manager.emp_id
        session.save()

        response = self.client.get(reverse("hr_leave_requests"))
        self.assertEqual(response.status_code, 302)  # Redirect
        self.assertIn('/home/', response.url)
    
    # --- THIS IS YOUR NEW TEST ---
    def test_hr_metrics_dashboard_view(self):
        """
        Test that the HR metrics dashboard calculates and displays key metrics.
        """
        dept_eng = Department.objects.create(dept_name="Engineering")
        role_dev = Role.objects.create(role_name="Developer")
        
        dev_user = Employee.objects.create(
            emp_name="Dev User",
            email="dev@example.com",
            password="hashed",
            dept_id=dept_eng.dept_id,
            role_id=role_dev.role_id,
            joining_date=date.today()
        )
        
        # This is the 1st pending request (from setUp)
        # self.leave_request is pending

        # Create an approved leave for today
        LeaveRequest.objects.create(
            employee=self.manager,
            leave_type=self.leave_type,
            start_date=date.today(),
            end_date=date.today(),
            status='Approved'
        )
        
        # Create a 2nd pending leave
        LeaveRequest.objects.create(
            employee=dev_user,
            leave_type=self.leave_type,
            start_date=date.today(),
            end_date=date.today(),
            status='Pending'
        )

        # --- Test the NEW URL ---
        response = self.client.get(reverse("hr_metrics"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'hr_metrics.html')

        # Check the "At-a-Glance" metrics
        metrics = response.context['metrics']
        self.assertEqual(metrics['on_leave_today'], 1)
        
        # --- FIX 2: Correct assertion ---
        # We have TWO pending requests (from setUp and this test)
        self.assertEqual(metrics['pending_requests'], 2) 
        
        self.assertEqual(metrics['total_days_ytd'], 1)

    def test_hr_leave_reports_view_accessible(self):
        response = self.client.get(reverse("hr_leave_reports"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'hr_leave_reports.html')
        self.assertIn('records', response.context)

    def test_hr_leave_reports_filters_by_status(self):
        approved_leave = LeaveRequest.objects.create(
            employee=self.manager,
            leave_type=self.leave_type,
            start_date=date.today(),
            end_date=date.today(),
            status='Approved'
        )
        response = self.client.get(reverse("hr_leave_reports"), {'status': 'Approved'})
        self.assertEqual(response.status_code, 200)
        records = response.context['records']
        self.assertTrue(all(record.status == 'Approved' for record in records))
        self.assertIn(approved_leave.leave_id, [record.leave_id for record in records])

    def test_hr_leave_reports_csv_export(self):
        LeaveRequest.objects.create(
            employee=self.manager,
            leave_type=self.leave_type,
            start_date=date.today(),
            end_date=date.today(),
            status='Approved'
        )
        response = self.client.get(reverse("hr_leave_reports"), {'export': 'csv'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('leave_report_', response['Content-Disposition'])
        content = response.content.decode('utf-8')
        self.assertIn(self.manager.emp_name, content)


class HRPasswordPolicyTests(TestCase):
    def setUp(self):
        # Create HR employee
        self.hr = Employee.objects.create(
            emp_name="HR User",
            email="hr@example.com",
            password="hashed",
            dept_id=5,
            role_id=4,  # HR
            joining_date=date.today()
        )

        # Client and session
        self.client = Client()
        session = self.client.session
        session['employee_id'] = self.hr.emp_id
        session.save()

    def test_update_password_policy(self):
        # New policy values
        data = {
            'min_length': 12,
            'require_uppercase': True,
            'require_lowercase': True,
            'require_digit': True,
            'require_special': True
        }

        response = self.client.post(reverse('update_password_policy'), data, follow=True)

        # Check redirect
        self.assertEqual(response.status_code, 200)

        # Messages check
        messages = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("Password policy updated successfully" in m for m in messages))

        # Check that ACTIVE_PASSWORD_POLICY is updated
        self.assertEqual(ACTIVE_PASSWORD_POLICY.min_length, 12)
        self.assertTrue(ACTIVE_PASSWORD_POLICY.require_uppercase)
        self.assertTrue(ACTIVE_PASSWORD_POLICY.require_lowercase)
        self.assertTrue(ACTIVE_PASSWORD_POLICY.require_digit)
        self.assertTrue(ACTIVE_PASSWORD_POLICY.require_special)