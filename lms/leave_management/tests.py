from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Employee
from .models import LeaveType, LeaveRequest


class ApplyForLeaveViewTests(TestCase):
    def setUp(self):
        self.employee = Employee.objects.create(
            emp_name='Alice',
            email='alice@example.com',
            password='secret',  # nosec B106
            dept_id=1,
            role_id=1,
            joining_date=timezone.now().date(),
        )
        self.leave_type = LeaveType.objects.create(leave_name='Casual', max_days=10)
        self.url = reverse('apply_leave')

    def _login(self):
        session = self.client.session
        session['employee_id'] = self.employee.emp_id
        session.save()

    def test_get_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_get_renders_form_when_logged_in(self):
        self._login()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'apply_leave.html')
        # Ensure leave types are provided
        self.assertIn('leave_types', response.context)
        self.assertGreaterEqual(len(response.context['leave_types']), 1)

    def test_post_invalid_missing_dates(self):
        self._login()
        response = self.client.post(self.url, data={
            'leave_type_id': str(self.leave_type.leave_type_id),
            'start_date': '',
            'end_date': '',
            'reason': 'Family event',
        })
        # Should redirect back to apply form with error message
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, self.url)
        self.assertEqual(LeaveRequest.objects.count(), 0)

    def test_post_invalid_end_before_start(self):
        self._login()
        response = self.client.post(self.url, data={
            'leave_type_id': str(self.leave_type.leave_type_id),
            'start_date': '2025-01-10',
            'end_date': '2025-01-05',
            'reason': 'Trip',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, self.url)
        self.assertEqual(LeaveRequest.objects.count(), 0)

    def test_post_valid_creates_leave_and_redirects(self):
        self._login()
        payload = {
            'leave_type_id': str(self.leave_type.leave_type_id),
            'start_date': '2025-02-01',
            'end_date': '2025-02-03',
            'reason': 'Personal work',
        }
        response = self.client.post(self.url, data=payload)
        # Redirect to history on success
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('leave_history'))

        self.assertEqual(LeaveRequest.objects.count(), 1)
        lr = LeaveRequest.objects.first()
        self.assertEqual(lr.employee, self.employee)
        self.assertEqual(lr.leave_type, self.leave_type)
        self.assertEqual(str(lr.start_date), payload['start_date'])
        self.assertEqual(str(lr.end_date), payload['end_date'])
        self.assertEqual(lr.reason, payload['reason'])
        self.assertEqual(lr.status, 'Pending')

    def test_post_requires_login(self):
        response = self.client.post(self.url, data={})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)
        self.assertEqual(LeaveRequest.objects.count(), 0)
