import csv
from datetime import date

from django import forms
from django.contrib import messages
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_http_methods

from accounts.models import Employee
from accounts.models import PasswordPolicy
from leave_management.models import LeaveType, LeaveRequest, STATUS_CHOICES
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

@require_http_methods(["GET"])
def hr_leave_reports(request):
    if (resp := _require_login(request)):
        return resp
    current_employee = _get_current_employee(request)
    if not _require_hr(current_employee):
        messages.error(request, "Access denied")
        return redirect('home')

    raw_start = request.GET.get('start_date', '')
    raw_end = request.GET.get('end_date', '')
    selected_status = request.GET.get('status', 'all')
    selected_department = request.GET.get('department', 'all')
    selected_leave_type = request.GET.get('leave_type', 'all')

    start_date = parse_date(raw_start) if raw_start else None
    end_date = parse_date(raw_end) if raw_end else None

    if start_date and end_date and end_date < start_date:
        messages.error(request, "End date cannot be earlier than start date.")
        start_date, end_date = end_date, start_date
        raw_start, raw_end = start_date.isoformat(), end_date.isoformat()

    queryset = LeaveRequest.objects.select_related('employee', 'leave_type', 'manager').order_by('-start_date')

    if start_date:
        queryset = queryset.filter(start_date__gte=start_date)
    if end_date:
        queryset = queryset.filter(end_date__lte=end_date)
    if selected_status != 'all':
        queryset = queryset.filter(status=selected_status)
    if selected_department != 'all':
        try:
            dept_value = int(selected_department)
            queryset = queryset.filter(employee__dept_id=dept_value)
        except (TypeError, ValueError):
            messages.error(request, "Invalid department filter ignored.")
    if selected_leave_type != 'all':
        try:
            lt_value = int(selected_leave_type)
            queryset = queryset.filter(leave_type_id=lt_value)
        except (TypeError, ValueError):
            messages.error(request, "Invalid leave type filter ignored.")

    department_lookup = {dept.dept_id: dept.dept_name for dept in Department.objects.all()}
    records = list(queryset)
    for record in records:
        if record.employee.dept_id is None:
            record.department_name = None
        else:
            record.department_name = department_lookup.get(
                record.employee.dept_id,
                f"Department {record.employee.dept_id}"
            )

    total_requests = len(records)
    total_employees = len({record.employee_id for record in records})
    total_days = sum(record.total_days for record in records)

    status_breakdown = (
        queryset.values('status')
        .annotate(count=Count('leave_id'))
        .order_by('-count')
    )
    leave_type_breakdown = (
        queryset.values('leave_type__leave_name')
        .annotate(count=Count('leave_id'))
        .order_by('-count')
    )
    dept_breakdown_raw = (
        queryset.values('employee__dept_id')
        .annotate(count=Count('leave_id'))
        .order_by('-count')
    )
    department_breakdown = [
        {
            'name': department_lookup.get(row['employee__dept_id'], f"Department {row['employee__dept_id']}"),
            'count': row['count'],
        }
        for row in dept_breakdown_raw
        if row['employee__dept_id'] is not None
    ]

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename=leave_report_{timezone.now().date()}.csv'
        writer = csv.writer(response)
        writer.writerow([
            'Employee',
            'Department',
            'Leave Type',
            'Start Date',
            'End Date',
            'Status',
            'Total Days',
            'Reason',
            'Manager',
            'Manager Comment',
        ])
        for record in records:
            dept_name = ''
            if record.employee.dept_id is not None:
                dept_name = department_lookup.get(record.employee.dept_id, f"Department {record.employee.dept_id}")
            writer.writerow([
                record.employee.emp_name,
                dept_name,
                record.leave_type.leave_name if record.leave_type else '',
                record.start_date,
                record.end_date,
                record.status,
                record.total_days,
                record.reason or '',
                record.manager.emp_name if record.manager else '',
                record.manager_comment or '',
            ])
        return response

    departments = [{'id': 'all', 'name': 'All Departments'}]
    for dept in Department.objects.order_by('dept_name'):
        departments.append({'id': str(dept.dept_id), 'name': dept.dept_name})

    # Get unique leave types by name (in case of duplicates)
    seen_names = set()
    unique_leave_types = []
    for lt in LeaveType.objects.order_by('leave_name'):
        if lt.leave_name not in seen_names:
            unique_leave_types.append({'id': str(lt.leave_type_id), 'name': lt.leave_name})
            seen_names.add(lt.leave_name)
    leave_types = [{'id': 'all', 'name': 'All Leave Types'}] + unique_leave_types

    statuses = [('all', 'All Statuses')] + list(STATUS_CHOICES)
    export_params = request.GET.copy()
    export_params['export'] = 'csv'

    context = {
        'emp_name': current_employee.emp_name,
        'records': records,
        'total_requests': total_requests,
        'total_employees': total_employees,
        'total_days': total_days,
        'status_breakdown': status_breakdown,
        'leave_type_breakdown': leave_type_breakdown,
        'department_breakdown': department_breakdown,
        'departments': departments,
        'leave_types': leave_types,
        'statuses': statuses,
        'filters': {
            'start_date': raw_start,
            'end_date': raw_end,
            'status': selected_status,
            'department': selected_department,
            'leave_type': selected_leave_type,
        },
        'department_lookup': department_lookup,
        'export_query': export_params.urlencode(),
    }
    return render(request, 'hr_leave_reports.html', context)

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
