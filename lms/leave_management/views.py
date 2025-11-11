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
        'leave_history': leave_history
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
            
        reason = request.POST.get('reason')

        lt = LeaveType.objects.get(pk=leave_type_id)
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

def manager_pending_requests(request):
    if (resp := _require_login(request)): return resp
    current_employee = _get_current_employee(request)
    if not _require_manager(current_employee):
        return redirect('home')
    # simplest: show all pending; refine by dept if needed
    pending = LeaveRequest.objects.filter(status='Pending').order_by('applied_on')
    return render(request, 'manager_requests.html', {'pending': pending})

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
        fail_silently=True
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