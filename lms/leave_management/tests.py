from datetime import timedelta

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
        self.leave_type = LeaveType.objects.create(
            leave_name='Casual',
            max_days=10,
            role_id=self.employee.role_id
        )
        self.future_start = timezone.now().date() + timedelta(days=2)
        self.future_end = self.future_start + timedelta(days=2)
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
            'start_date': self.future_start.isoformat(),
            'end_date': self.future_end.isoformat(),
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


class CancellationFlowTests(TestCase):
    def setUp(self):
        self.employee = Employee.objects.create(
            emp_name='Bob',
            email='bob@example.com',
            password='secret',  # nosec B106
            dept_id=1,
            role_id=1,
            joining_date=timezone.now().date(),
        )
        self.manager = Employee.objects.create(
            emp_name='Manager Mike',
            email='mike.manager@example.com',
            password='secret',  # nosec B106
            dept_id=1,
            role_id=2,
            joining_date=timezone.now().date(),
        )
        self.leave_type = LeaveType.objects.create(leave_name='Sick', max_days=10)

    def _login_as(self, user: Employee):
        session = self.client.session
        session['employee_id'] = user.emp_id
        session.save()

    def test_request_cancellation_for_future_approved_leave(self):
        future_start = timezone.now().date() + timedelta(days=7)
        lr = LeaveRequest.objects.create(
            employee=self.employee,
            leave_type=self.leave_type,
            start_date=future_start,
            end_date=future_start,
            reason='Need to cancel',
            status='Approved'
        )
        self._login_as(self.employee)
        url = reverse('request_cancellation', args=[lr.leave_id])
        comment = 'Project schedule shifted'
        resp = self.client.post(url, data={'employee_comment': comment})
        self.assertEqual(resp.status_code, 302)
        lr.refresh_from_db()
        self.assertEqual(lr.status, 'CancelRequested')
        self.assertEqual(lr.cancellation_reason, comment)
        self.assertIsNone(lr.manager)
        self.assertIsNone(lr.manager_comment)
        self.assertIsNone(lr.decided_at)

    def test_request_cancellation_denied_for_past_or_current_leaves(self):
        today = timezone.now().date()
        lr_today = LeaveRequest.objects.create(
            employee=self.employee,
            leave_type=self.leave_type,
            start_date=today,
            end_date=today,
            reason='same day',
            status='Approved'
        )
        self._login_as(self.employee)
        url_today = reverse('request_cancellation', args=[lr_today.leave_id])
        resp_today = self.client.post(url_today, data={'employee_comment': 'Too late'})
        self.assertEqual(resp_today.status_code, 302)
        lr_today.refresh_from_db()
        self.assertEqual(lr_today.status, 'Approved')  # unchanged
        self.assertIsNone(lr_today.cancellation_reason)

    def test_manager_approves_cancellation(self):
        future = timezone.now().date() + timedelta(days=7)
        lr = LeaveRequest.objects.create(
            employee=self.employee,
            leave_type=self.leave_type,
            start_date=future,
            end_date=future,
            reason='Need to cancel',
            status='CancelRequested',
            cancellation_reason='Family emergency'
        )
        self._login_as(self.manager)
        url = reverse('approve_cancellation', args=[lr.leave_id])
        resp = self.client.post(url, data={'manager_comment': 'ok'})
        self.assertEqual(resp.status_code, 302)
        lr.refresh_from_db()
        self.assertEqual(lr.status, 'Cancelled')
        self.assertEqual(lr.manager, self.manager)
        self.assertIsNotNone(lr.decided_at)
        self.assertEqual(lr.cancellation_reason, 'Family emergency')

    def test_manager_rejects_cancellation(self):
        future = timezone.now().date() + timedelta(days=7)
        lr = LeaveRequest.objects.create(
            employee=self.employee,
            leave_type=self.leave_type,
            start_date=future,
            end_date=future,
            reason='Need to cancel',
            status='CancelRequested',
            cancellation_reason='Family emergency'
        )
        self._login_as(self.manager)
        url = reverse('reject_cancellation', args=[lr.leave_id])
        resp = self.client.post(url, data={'manager_comment': 'no'})
        self.assertEqual(resp.status_code, 302)
        lr.refresh_from_db()
        self.assertEqual(lr.status, 'Approved')
        self.assertEqual(lr.manager, self.manager)
        self.assertIsNotNone(lr.decided_at)
        self.assertEqual(lr.cancellation_reason, 'Family emergency')

