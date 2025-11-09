from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import Employee
from leave_management.models import LeaveType, LeaveQuota, LeaveRequest

class HRViewsTestCase(TestCase):
    def setUp(self):
        # Create HR user
        self.hr_user = Employee.objects.create_user(
            username='hruser', password='test123', role_id=4
        )
        # Create manager user (for leave requests)
        self.manager_user = Employee.objects.create_user(
            username='manager', password='test123', role_id=3
        )
        # Create intern (for leave quota)
        self.intern_user = Employee.objects.create_user(
            username='intern', password='test123', role_id=1
        )

        # Create leave type and quota
        self.casual_leave = LeaveType.objects.create(type_name="Casual Leave", role_id=1)
        self.sick_leave = LeaveType.objects.create(type_name="Sick Leave", role_id=1)
        LeaveQuota.objects.create(role_id=1, leave_type=self.casual_leave, max_leaves=5)

        # Create a leave request from manager for HR to approve
        self.leave_request = LeaveRequest.objects.create(
            user=self.manager_user,
            leave_type=self.casual_leave,
            start_date="2025-11-01",
            end_date="2025-11-02",
            reason="Family event",
            status="PENDING",
        )

        self.client = Client()

    def test_hr_dashboard_access(self):
        self.client.login(username='hruser', password='test123')
        response = self.client.get(reverse('hr_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'hr/hr_dashboard.html')

    def test_leave_requests_page(self):
        self.client.login(username='hruser', password='test123')
        response = self.client.get(reverse('hr_leave_requests'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Family event")

    def test_set_leave_quota_page(self):
        self.client.login(username='hruser', password='test123')
        response = self.client.get(reverse('hr_set_leave_quotas'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Casual Leave")

    def test_non_hr_cannot_access(self):
        self.client.login(username='manager', password='test123')
        response = self.client.get(reverse('hr_dashboard'))
        # should redirect or forbid access
        self.assertNotEqual(response.status_code, 200)
