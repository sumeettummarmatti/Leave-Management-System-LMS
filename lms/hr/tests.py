from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.messages import get_messages
from datetime import date

from accounts.models import Employee
from leave_management.models import LeaveType, LeaveRequest
from accounts.views import hash_password


class HRViewTests(TestCase):
    def setUp(self):
        self.client = Client()

        # Create sample employees
        self.hr_user = Employee.objects.create(
            emp_id=100,
            emp_name="HR User",
            email="hr@example.com",
            password=hash_password("hrpass"),
            dept_id=1,
            role_id=4,  # HR
            joining_date=date.today()
        )
        self.manager = Employee.objects.create(
            emp_id=101,
            emp_name="Manager",
            email="manager@example.com",
            password=hash_password("managerpass"),
            dept_id=1,
            role_id=3,
            joining_date=date.today()
        )
        self.intern = Employee.objects.create(
            emp_id=102,
            emp_name="Intern",
            email="intern@example.com",
            password=hash_password("internpass"),
            dept_id=1,
            role_id=1,
            joining_date=date.today()
        )

        # Create leave types (role-based)
        self.leave_type_intern = LeaveType.objects.create(
            leave_type="Casual Leave", max_days=5, role_id=1
        )
        self.leave_type_manager = LeaveType.objects.create(
            leave_type="Casual Leave", max_days=10, role_id=3
        )

        # Sample leave requests
        self.request1 = LeaveRequest.objects.create(
            employee=self.manager,
            leave_type=self.leave_type_manager,
            start_date=date.today(),
            end_date=date.today(),
            reason="Family emergency",
            status="Pending",
        )
        self.request2 = LeaveRequest.objects.create(
            employee=self.intern,
            leave_type=self.leave_type_intern,
            start_date=date.today(),
            end_date=date.today(),
            reason="Medical",
            status="Pending",
        )

        # Log in as HR
        session = self.client.session
        session["employee_id"] = self.hr_user.emp_id
        session["employee_name"] = self.hr_user.emp_name
        session["role_id"] = self.hr_user.role_id
        session.save()

    def test_hr_dashboard_accessible(self):
        """HR should access dashboard successfully"""
        response = self.client.get(reverse("hr_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "hr/hr_dashboard.html")

    def test_non_hr_redirected_from_hr_dashboard(self):
        """Non-HR users must be blocked"""
        session = self.client.session
        session["role_id"] = 2
        session.save()
        response = self.client.get(reverse("hr_dashboard"))
        self.assertEqual(response.status_code, 302)

    def test_hr_can_view_manager_leave_requests_only(self):
        """HR should only see manager role leave requests"""
        response = self.client.get(reverse("hr_leave_requests"))
        self.assertContains(response, self.manager.emp_name)
        self.assertNotContains(response, self.intern.emp_name)

    def test_hr_can_approve_leave_request(self):
        """HR can approve pending manager leave request"""
        response = self.client.post(reverse("hr_approve_leave", args=[self.request1.id]))
        self.request1.refresh_from_db()
        self.assertEqual(self.request1.status, "Approved")

    def test_hr_can_reject_leave_request(self):
        """HR can reject pending manager leave request"""
        response = self.client.post(reverse("hr_reject_leave", args=[self.request1.id]))
        self.request1.refresh_from_db()
        self.assertEqual(self.request1.status, "Rejected")

    def test_hr_can_update_leave_quota(self):
        """HR can update max leave days per role"""
        data = {
            "leave_type": self.leave_type_manager.id,
            "max_days": 15
        }
        response = self.client.post(reverse("hr_set_leave_quota"), data)
        self.leave_type_manager.refresh_from_db()
        self.assertEqual(self.leave_type_manager.max_days, 15)
        messages = [m.message for m in get_messages(response.wsgi_request)]
        self.assertIn("Leave quota updated successfully", messages)
