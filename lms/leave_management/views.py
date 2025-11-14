from accounts.models import Employee
from django.shortcuts import render, redirect
from django.contrib import messages
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.core.mail import send_mail
from django.conf import settings
from .models import LeaveType, LeaveRequest
import logging
import os
from datetime import datetime
from datetime import date, timedelta


# Configure Logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(log_dir, exist_ok=True)

log_filename = os.path.join(log_dir, f"leave_log_{datetime.now().strftime('%Y%m%d')}.log")
file_handler = logging.FileHandler(log_filename, mode='a', encoding='utf-8')

formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
file_handler.setFormatter(formatter)

if not logger.handlers:
    logger.addHandler(file_handler)


def leave_balance_view(request):
    if 'employee_id' not in request.session:
        return redirect('login')
    
    try:
        current_employee = Employee.objects.get(emp_id=request.session['employee_id'])
    except Employee.DoesNotExist:
        return redirect('logout')

    all_leave_types = LeaveType.objects.filter(role_id=current_employee.role_id)
    approved_requests = LeaveRequest.objects.filter(employee=current_employee, status='Approved')
    
    balances = []
    for leave_type in all_leave_types:
        requests_for_this_type = approved_requests.filter(leave_type=leave_type)
        total_days_taken = 0
        for req in requests_for_this_type:
            total_days_taken += req.total_days
        remaining_balance = leave_type.max_days - total_days_taken
        balances.append({
            'name': leave_type.leave_name,
            'max': leave_type.max_days,
            'taken': total_days_taken,
            'balance': remaining_balance
        })

    context = {
        'balances': balances
    }
    return render(request, 'leave_balance.html', context)


def leave_history_view(request):
    if 'employee_id' not in request.session:
        return redirect('login')

    try:
        current_employee = Employee.objects.get(emp_id=request.session['employee_id'])
    except Employee.DoesNotExist:
        return redirect('logout')
    leave_history = LeaveRequest.objects.filter(employee=current_employee).order_by('-applied_on')

    context = {
        'leave_history': leave_history,
        'today': timezone.now().date()
    }
    return render(request, 'leave_history.html', context)


def _get_current_employee(request):
    return Employee.objects.get(emp_id=request.session['employee_id'])

def _require_login(request):
    if 'employee_id' not in request.session:
        return redirect('login')
    return None

#  role_id | role_name 
# ---------+-----------
#        1 | Developer
#        2 | Manager
#        3 | HR

def _require_manager(current_employee):
    return current_employee.role_id == 2  

def _remaining_leave_balance(employee, leave_type):
    relevant_requests = LeaveRequest.objects.filter(
        employee=employee,
        leave_type=leave_type,
        status__in=['Approved', 'Pending', 'CancelRequested']
    )
    total_days_taken = sum(req.total_days for req in relevant_requests)
    remaining = leave_type.max_days - total_days_taken
    return remaining if remaining > 0 else 0

@require_http_methods(["GET", "POST"])
def apply_for_leave(request):
    if (resp := _require_login(request)): return resp
    current_employee = _get_current_employee(request)
    logger.info(f"{current_employee.email} opened Apply Leave page")

    if request.method == 'POST':
        leave_type_id = request.POST.get('leave_type_id')
        start_date_str = request.POST.get('start_date')
        end_date_str = request.POST.get('end_date')

        logger.info(f"Leave apply attempt by {current_employee.email} | Type ID: {leave_type_id} | Dates: {start_date_str} to {end_date_str}")

        start_dt = parse_date(start_date_str)
        end_dt = parse_date(end_date_str)

        if not start_dt or not end_dt:
            messages.error(request, 'Please provide valid start and end dates.')
            return redirect('apply_leave')

        if end_dt < start_dt:
            messages.error(request, 'End date cannot be earlier than start date.')
            return redirect('apply_leave')

        today = timezone.now().date()
        next_day = today + timedelta(days=1)
        if start_dt < next_day:
            messages.warning(request, 'Start date must be at least one day after today.')
            return redirect('apply_leave')

        reason = request.POST.get('reason')

        try:
            lt = LeaveType.objects.get(pk=leave_type_id, role_id=current_employee.role_id)
        except LeaveType.DoesNotExist:
            messages.error(request, 'Selected leave type is not available.')
            logger.warning(f"Invalid leave type selection by {current_employee.email}: {leave_type_id}")
            return redirect('apply_leave')

        requested_days = (end_dt - start_dt).days + 1
        if requested_days <= 0:
            messages.error(request, 'Leave duration must be at least one day.')
            return redirect('apply_leave')

        if requested_days > lt.max_days:
            messages.warning(
                request,
                f'You cannot request more than {lt.max_days} days for {lt.leave_name}.'
            )
            logger.warning(
                f"{current_employee.email} attempted to request {requested_days} days "
                f"exceeding max {lt.max_days} for {lt.leave_name}"
            )
            return redirect('apply_leave')

        remaining_balance = _remaining_leave_balance(current_employee, lt)
        if remaining_balance == 0:
            msg = f'You have no {lt.leave_name} remaining.'
            messages.warning(request, msg)
            logger.warning(f"{current_employee.email} attempted leave with zero balance for {lt.leave_name}")
            return redirect('apply_leave')

        if requested_days > remaining_balance:
            msg = f'You only have {remaining_balance} days of {lt.leave_name} remaining.'
            messages.warning(request, msg)
            logger.warning(
                f"{current_employee.email} attempted to request {requested_days} days "
                f"of {lt.leave_name} with balance {remaining_balance}"
            )
            return redirect('apply_leave')

        LeaveRequest.objects.create(
            employee=current_employee,
            leave_type=lt,
            start_date=start_dt,
            end_date=end_dt,
            reason=reason,
            status='Pending'
        )
        messages.success(request, 'Leave request submitted.')
        logger.info(f"Leave request submitted by {current_employee.email}")
        return redirect('leave_history')

    leave_types = LeaveType.objects.filter(role_id=current_employee.role_id)
    return render(request, 'apply_leave.html', {'leave_types': leave_types})

@require_http_methods(["POST"])
def approve_leave(request, leave_id):
    if (resp := _require_login(request)): return resp
    current_employee = _get_current_employee(request)
    if not _require_manager(current_employee):
        return redirect('home')

    comment = request.POST.get('manager_comment', '')
    lr = LeaveRequest.objects.get(pk=leave_id, status='Pending')
    lr.status = 'Approved'
    lr.manager = current_employee
    lr.manager_comment = comment
    lr.decided_at = timezone.now()
    lr.save()
    logger.info(f"Leave {leave_id} approved by {current_employee.email} for {lr.employee.email}")

    send_mail(
        subject='Your leave request has been Approved',
        message=f'Hi {lr.employee.emp_name}, your leave request was Approved. Comment: {comment}',
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[lr.employee.email],
        fail_silently=True #change to see errors if faced
    )
    messages.success(request, 'Leave approved.')
    return redirect('manager_requests')

@require_http_methods(["POST"])
def reject_leave(request, leave_id):
    if (resp := _require_login(request)): return resp
    current_employee = _get_current_employee(request)
    if not _require_manager(current_employee):
        return redirect('home')

    comment = request.POST.get('manager_comment', '')
    lr = LeaveRequest.objects.get(pk=leave_id, status='Pending')
    lr.status = 'Rejected'
    lr.manager = current_employee
    lr.manager_comment = comment
    lr.decided_at = timezone.now()
    lr.save()
    logger.warning(f"Leave {leave_id} rejected by {current_employee.email} for {lr.employee.email}")

    send_mail(
        subject='Your leave request has been Rejected',
        message=f'Hi {lr.employee.emp_name}, your leave request was Rejected. Comment: {comment}',
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[lr.employee.email],
        fail_silently=True
    )
    messages.info(request, 'Leave rejected.')
    return redirect('manager_requests')

@require_http_methods(["POST"])
def request_cancellation(request, leave_id):
    if (resp := _require_login(request)): return resp
    current_employee = _get_current_employee(request)
    # Only allow cancellation requests for the employee's own Approved future-dated leaves
    try:
        lr = LeaveRequest.objects.get(
            pk=leave_id,
            employee=current_employee,
            status='Approved'
        )
    except LeaveRequest.DoesNotExist:
        messages.error(request, 'Leave not eligible for cancellation.')
        return redirect('leave_history')

    today = date.today()
    if lr.start_date <= today:
        messages.error(request, 'Only future leaves can be requested for cancellation.')
        return redirect('leave_history')

    employee_comment = request.POST.get('employee_comment', '').strip()
    lr.status = 'CancelRequested'
    lr.cancellation_reason = employee_comment or None
    # Reset decision related fields so managers can review afresh
    lr.manager = None
    lr.manager_comment = None
    lr.decided_at = None
    lr.save()
    logger.info(f"Cancellation requested by {current_employee.email} for leave {leave_id}")
    messages.success(request, 'Cancellation request submitted for manager approval.')
    return redirect('leave_history')

def manager_pending_requests(request):
    if (resp := _require_login(request)): return resp
    current_employee = _get_current_employee(request)
    if not _require_manager(current_employee):
        return redirect('home')
    pending = LeaveRequest.objects.filter(status='Pending').order_by('applied_on')
    cancel_pending = LeaveRequest.objects.filter(status='CancelRequested').order_by('applied_on')
    return render(request, 'manager_requests.html', {'pending': pending, 'cancel_pending': cancel_pending})

@require_http_methods(["POST"])
def approve_cancellation(request, leave_id):
    if (resp := _require_login(request)): return resp
    current_employee = _get_current_employee(request)
    if not _require_manager(current_employee):
        return redirect('home')
    comment = request.POST.get('manager_comment', '')
    lr = LeaveRequest.objects.get(pk=leave_id, status='CancelRequested')
    lr.status = 'Cancelled'
    lr.manager = current_employee
    lr.manager_comment = comment
    lr.decided_at = timezone.now()
    lr.save()
    logger.info(f"Cancellation approved by {current_employee.email} for leave {leave_id}")
    message_lines = [
        f'Hi {lr.employee.emp_name}, your cancellation request was Approved.',
    ]
    if comment:
        message_lines.append(f'Manager comment: {comment}')
    if lr.cancellation_reason:
        message_lines.append(f'Your reason: {lr.cancellation_reason}')
    send_mail(
        subject='Your leave cancellation has been Approved',
        message='\n'.join(message_lines),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[lr.employee.email],
        fail_silently=True
    )
    messages.success(request, 'Cancellation approved.')
    return redirect('manager_requests')

@require_http_methods(["POST"])
def reject_cancellation(request, leave_id):
    if (resp := _require_login(request)): return resp
    current_employee = _get_current_employee(request)
    if not _require_manager(current_employee):
        return redirect('home')
    comment = request.POST.get('manager_comment', '')
    lr = LeaveRequest.objects.get(pk=leave_id, status='CancelRequested')
    # Revert to Approved since cancellation is rejected
    lr.status = 'Approved'
    lr.manager = current_employee
    lr.manager_comment = comment
    lr.decided_at = timezone.now()
    lr.save()
    logger.info(f"Cancellation rejected by {current_employee.email} for leave {leave_id}")
    message_lines = [
        f'Hi {lr.employee.emp_name}, your cancellation request was Rejected.',
    ]
    if comment:
        message_lines.append(f'Manager comment: {comment}')
    if lr.cancellation_reason:
        message_lines.append(f'Your reason: {lr.cancellation_reason}')
    send_mail(
        subject='Your leave cancellation has been Rejected',
        message='\n'.join(message_lines),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[lr.employee.email],
        fail_silently=True
    )
    messages.info(request, 'Cancellation rejected.')
    return redirect('manager_requests')