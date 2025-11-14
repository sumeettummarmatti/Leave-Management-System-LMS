# manager_dashboard/tests.py
from django.test import TestCase, Client
from django.urls import reverse
from django.core import mail
from accounts.models import Employee
from .models import Department, Role # <-- Import from this app
import hashlib
from leave_management.models import LeaveRequest, LeaveType
from datetime import date, timedelta
from django.utils import timezone

# Helper function from your accounts app
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

class ManagerDashboardTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.password = "testpass123"  # nosec B105        
        
        # Create shared department
        self.dept = Department.objects.create(dept_name="Test Dept")
        
        # Create Roles
        self.manager_role = Role.objects.create(role_name="Manager")
        self.employee_role = Role.objects.create(role_name="Employee")

        # Create a Manager user
        self.manager_user = Employee.objects.create(
            emp_name="Test Manager",
            email="manager@example.com",
            password=hash_password(self.password),
            dept_id=self.dept.dept_id,    # Use the integer ID
            role_id=self.manager_role.role_id # Use the integer ID
        )
        
        # Create a regular Employee user
        self.employee_user = Employee.objects.create(
            emp_name="Test Employee",
            email="employee@example.com",
            password=hash_password(self.password),
            dept_id=self.dept.dept_id,    # Use the integer ID
            role_id=self.employee_role.role_id # Use the integer ID
        )

    def login_client(self, user):
        """Logs in either the manager or employee."""
        session = self.client.session
        session['employee_id'] = user.emp_id
        session['employee_name'] = user.emp_name
        session.save()

    def test_employee_cannot_access_team_balances(self):
        self.login_client(self.employee_user)
        url = reverse('team_balances')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('home'))

    def test_manager_can_access_team_balances(self):
        self.login_client(self.manager_user)
        url = reverse('team_balances')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'team_balances.html')

    def test_team_balance_view_shows_all_employees(self):
        self.login_client(self.manager_user)
        url = reverse('team_balances')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue('team_list' in response.context)
        self.assertEqual(len(response.context['team_list']), 2)

    def test_manager_can_access_calendar(self):
        """
        Test that a manager can successfully view the team calendar page.
        """
        self.login_client(self.manager_user)
        url = reverse('team_calendar')
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'team_calendar.html')

    def test_calendar_shows_approved_leave(self):
        """
        Test that the calendar view context includes an employee on approved leave.
        """
        self.login_client(self.manager_user)

        leave_type = LeaveType.objects.create(leave_name="Sick", max_days=10)
        today = date.today()
        LeaveRequest.objects.create(
            employee=self.employee_user,
            leave_type=leave_type,
            start_date=today,
            end_date=today,
            status='Approved'
        )

        url = reverse('team_calendar') 
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)

        calendar_data = response.context['calendar_weeks']
        found = False
        for week in calendar_data:
            for day_info in week:
                if day_info and day_info['day'] == today.day:
                    self.assertIn(self.employee_user.emp_name, day_info['leaves'])
                    found = True

        self.assertTrue(found, "Approved leave was not found in the calendar context")

    def test_tc_manager_04_approval_rejection_notification(self):
        """TC-Manager-04: Test email notifications for leave approval/rejection"""
        # Ensure manager has role_id=2 (as required by _require_manager)
        self.manager_user.role_id = 2
        self.manager_user.save()
        
        leave_type = LeaveType.objects.create(leave_name="Sick", max_days=10, role_id=self.employee_role.role_id)
        future_start = timezone.now().date() + timedelta(days=2)
        
        # Create a pending leave request
        leave_request = LeaveRequest.objects.create(
            employee=self.employee_user,
            leave_type=leave_type,
            start_date=future_start,
            end_date=future_start,
            reason='Sick day',
            status='Pending'
        )
        
        # Test approval notification
        self.login_client(self.manager_user)
        mail.outbox.clear()
        url = reverse('approve_leave', args=[leave_request.leave_id])
        response = self.client.post(url, data={'manager_comment': 'Approved'})
        
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.subject, 'Your leave request has been Approved')
        self.assertIn(self.employee_user.email, email.to)
        self.assertIn('Approved', email.body)
        
        # Test rejection notification
        leave_request2 = LeaveRequest.objects.create(
            employee=self.employee_user,
            leave_type=leave_type,
            start_date=future_start + timedelta(days=5),
            end_date=future_start + timedelta(days=5),
            reason='Personal',
            status='Pending'
        )
        mail.outbox.clear()
        url = reverse('reject_leave', args=[leave_request2.leave_id])
        response = self.client.post(url, data={'manager_comment': 'Not approved'})
        
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.subject, 'Your leave request has been Rejected')
        self.assertIn(self.employee_user.email, email.to)
        self.assertIn('Rejected', email.body)