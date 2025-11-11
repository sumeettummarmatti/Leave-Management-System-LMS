from django.shortcuts import render, redirect
from django.contrib import messages
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from leave_management.models import LeaveType, LeaveRequest
from accounts.models import Employee
from accounts.models import PasswordPolicy
from django import forms
from datetime import date
from django.db.models import Count
from manager_dashboard.models import Department


def _require_login(request):
    if 'employee_id' not in request.session:
        return redirect('login')
    return None

def _get_current_employee(request):
    return Employee.objects.get(emp_id=request.session['employee_id'])

def _require_hr(current_employee):
    return current_employee.role_id == 4 

def hr_dashboard(request):
    if (resp := _require_login(request)):
        return resp
    current_employee = _get_current_employee(request)
    if not _require_hr(current_employee):
        messages.error(request, "Access denied")
        return redirect('home')

    today = date.today()

    on_leave_today_count = LeaveRequest.objects.filter(
        status='Approved', 
        start_date__lte=today, 
        end_date__gte=today
    ).count()

    pending_requests_count = LeaveRequest.objects.filter(status='Pending').count()

    approved_leaves_ytd = LeaveRequest.objects.filter(
        status='Approved', 
        start_date__year=today.year
    )

    total_days_ytd = sum(leave.total_days for leave in approved_leaves_ytd)
    total_days_this_month = sum(leave.total_days for leave in approved_leaves_ytd if leave.start_date.month == today.month)

    leave_by_type = LeaveRequest.objects.filter(status='Approved') \
        .values('leave_type__leave_name') \
        .annotate(total=Count('leave_id')) \
        .order_by('-total')
    
    all_departments = Department.objects.all()
    leave_by_dept = []
    for dept in all_departments:
        count = LeaveRequest.objects.filter(
            status='Approved', 
            employee__dept_id=dept.dept_id
        ).count()
        leave_by_dept.append({'name': dept.dept_name, 'total': count})


    context = {
        'emp_name': current_employee.emp_name,
        'metrics': {
            'on_leave_today': on_leave_today_count,
            'pending_requests': pending_requests_count,
            'total_days_this_month': total_days_this_month,
            'total_days_ytd': total_days_ytd,
        },
        'leave_by_type': leave_by_type,
        'leave_by_dept': sorted(leave_by_dept, key=lambda x: x['total'], reverse=True),
    }
    return render(request, 'hr_dashboard.html', context)

@require_http_methods(["GET", "POST"])
def set_leave_quota(request):
    if (resp := _require_login(request)):
        return resp
    current_employee = _get_current_employee(request)
    if not _require_hr(current_employee):
        messages.error(request, "Access denied")
        return redirect('home')

    leave_types = LeaveType.objects.order_by('role_id', 'leave_name')

    roles = [
        {'role_id': 1, 'role_name': 'Intern'},
        {'role_id': 2, 'role_name': 'Manager'},
        {'role_id': 3, 'role_name': 'Developer'},
        {'role_id': 4, 'role_name': 'HR'},
    ]

    if request.method == 'POST':
        updated = False
        for lt in leave_types:
            key = f'leave_{lt.role_id}_{lt.leave_type_id}'
            max_days_str = request.POST.get(key)
            if max_days_str is not None:
                try:
                    lt.max_days = int(max_days_str)
                    lt.save()
                    updated = True
                except ValueError:
                    messages.error(request, f"Invalid value for {lt.leave_name} (Role {lt.role_id})")

        if updated:
            messages.success(request, "Leave quotas updated successfully")
        else:
            messages.warning(request, "No changes were made.")
        return redirect('hr_set_leave_quota')

    return render(request, 'hr_set_leave_quotas.html', {
        'leave_types': leave_types,
        'roles': roles
    })


def hr_leave_requests(request):
    if (resp := _require_login(request)):
        return resp
    current_employee = _get_current_employee(request)
    if not _require_hr(current_employee):
        messages.error(request, "Access denied")
        return redirect('home')

    all_departments = [
        (1, 'Engineering'), (2, 'Finance'), (3, 'Product Development'),
        (4, 'Manufacturing'), (5, 'Human Resources'), (6, 'Sales & Marketing'),
        (7, 'Customer Support'), (8, 'Operations')
    ]

    departments = [{'id': 'all', 'name': 'All'}] + [
        {'id': id, 'name': name} for id, name in all_departments
    ]

    selected_dept = request.GET.get('department', 'all')

    # Base queryset: all pending manager leaves
    leaves = LeaveRequest.objects.filter(status='Pending', employee__role_id=2)

    if selected_dept != 'all':
        leaves = leaves.filter(employee__dept_id=selected_dept)

    # If no managers in that dept, leave list will be empty
    no_managers = False
    if selected_dept != 'all':
        manager_count = Employee.objects.filter(role_id=2, dept_id=selected_dept).count()
        if manager_count == 0:
            no_managers = True

    context = {
        'leaves': leaves,
        'departments': departments,
        'selected_dept': selected_dept,
        'no_managers': no_managers,
    }
    return render(request, 'hr_leave_requests.html', context)

# Approve manager leave
@require_http_methods(["POST"])
def hr_approve_leave(request, leave_id):
    if (resp := _require_login(request)):
        return resp
    current_employee = _get_current_employee(request)
    if not _require_hr(current_employee):
        messages.error(request, "Access denied")
        return redirect('home')

    try:
        lr = LeaveRequest.objects.get(pk=leave_id, status='Pending', employee__role_id=2)
    except LeaveRequest.DoesNotExist:
        messages.error(request, "Leave not found or already decided")
        return redirect('hr_leave_requests')

    lr.status = 'Approved'
    lr.manager_comment = request.POST.get('comment', '')
    lr.decided_at = timezone.now()
    lr.save()

    messages.success(request, "Leave approved")
    return redirect('hr_leave_requests')

# Reject manager leave
@require_http_methods(["POST"])
def hr_reject_leave(request, leave_id):
    if (resp := _require_login(request)):
        return resp
    current_employee = _get_current_employee(request)
    if not _require_hr(current_employee):
        messages.error(request, "Access denied")
        return redirect('home')

    try:
        lr = LeaveRequest.objects.get(pk=leave_id, status='Pending', employee__role_id=2)
    except LeaveRequest.DoesNotExist:
        messages.error(request, "Leave not found or already decided")
        return redirect('hr_leave_requests')

    lr.status = 'Rejected'
    lr.manager_comment = request.POST.get('comment', '')
    lr.decided_at = timezone.now()
    lr.save()

    messages.info(request, "Leave rejected")
    return redirect('hr_leave_requests')


class PasswordPolicyForm(forms.ModelForm):
    class Meta:
        model = PasswordPolicy
        fields = ['min_length', 'require_uppercase', 'require_digit', 'require_special']
        widgets = {
            'min_length': forms.NumberInput(attrs={'min': 1}),
            'require_uppercase': forms.CheckboxInput(),
            'require_digit': forms.CheckboxInput(),
            'require_special': forms.CheckboxInput(),
        }

# --- View for updating password policy ---
from accounts.password_policy_defaults import ACTIVE_PASSWORD_POLICY
from .forms import PasswordPolicyForm  

def update_password_policy(request):
    if (resp := _require_login(request)):
        return resp
    current_employee = _get_current_employee(request)
    if not _require_hr(current_employee):
        messages.error(request, "Access denied")
        return redirect('home')

    list(messages.get_messages(request))
    
    # Pre-fill form from the active policy
    if request.method == 'POST':
        form = PasswordPolicyForm(request.POST)
        if form.is_valid():
            ACTIVE_PASSWORD_POLICY.min_length = form.cleaned_data['min_length']
            ACTIVE_PASSWORD_POLICY.require_uppercase = form.cleaned_data['require_uppercase']
            ACTIVE_PASSWORD_POLICY.require_digit = form.cleaned_data['require_digit']
            ACTIVE_PASSWORD_POLICY.require_special = form.cleaned_data['require_special']
            ACTIVE_PASSWORD_POLICY.require_lowercase = form.cleaned_data['require_lowercase']

            messages.success(request, "Password policy updated successfully")
            return redirect('update_password_policy')
        else:
            messages.error(request, "Failed to update policy")
    else:
        form = PasswordPolicyForm(initial={
            'min_length': ACTIVE_PASSWORD_POLICY.min_length,
            'require_uppercase': ACTIVE_PASSWORD_POLICY.require_uppercase,
            'require_lowercase': ACTIVE_PASSWORD_POLICY.require_lowercase,
            'require_digit': ACTIVE_PASSWORD_POLICY.require_digit,
            'require_special': ACTIVE_PASSWORD_POLICY.require_special,
        })

    return render(request, 'update_password_policy.html', {'form': form})

def hr_metrics_view(request):
    if (resp := _require_login(request)):
        return resp
    current_employee = _get_current_employee(request)
    if not _require_hr(current_employee):
        messages.error(request, "Access denied")
        return redirect('home')

    # --- METRICS LOGIC ---
    today = date.today()

    # 1. "At-a-Glance" Metrics
    on_leave_today_count = LeaveRequest.objects.filter(
        status='Approved', 
        start_date__lte=today, 
        end_date__gte=today
    ).count()

    pending_requests_count = LeaveRequest.objects.filter(status='Pending').count()

    approved_leaves_ytd = LeaveRequest.objects.filter(
        status='Approved', 
        start_date__year=today.year
    )

    total_days_ytd = sum(leave.total_days for leave in approved_leaves_ytd)
    total_days_this_month = sum(leave.total_days for leave in approved_leaves_ytd if leave.start_date.month == today.month)

    # 2. "Leave by Type" Metric
    leave_by_type = LeaveRequest.objects.filter(status='Approved') \
        .values('leave_type__leave_name') \
        .annotate(total=Count('leave_id')) \
        .order_by('-total')

    # 3. "Leave by Department" Metric
    all_departments = Department.objects.all()
    leave_by_dept = []
    for dept in all_departments:
        count = LeaveRequest.objects.filter(
            status='Approved', 
            employee__dept_id=dept.dept_id
        ).count()
        leave_by_dept.append({'name': dept.dept_name, 'total': count})

    context = {
        'emp_name': current_employee.emp_name,
        'metrics': {
            'on_leave_today': on_leave_today_count,
            'pending_requests': pending_requests_count,
            'total_days_this_month': total_days_this_month,
            'total_days_ytd': total_days_ytd,
        },
        'leave_by_type': leave_by_type,
        'leave_by_dept': sorted(leave_by_dept, key=lambda x: x['total'], reverse=True),
    }
    return render(request, 'hr_metrics.html', context)
