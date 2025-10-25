from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import logout as django_logout
from .models import Employee
from datetime import date
import hashlib
from leave_management.models import LeaveType, LeaveRequest
from .models import Employee

# Optional: simple hashing
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def register(request):
    if request.method == 'POST':
        emp_name = request.POST['emp_name']
        email = request.POST['email']
        password = request.POST['password']
        confirm_password = request.POST['confirm_password']
        dept_id = request.POST.get('dept_id')
        role_id = request.POST.get('role_id')

        if password != confirm_password:
            messages.error(request, 'Passwords do not match')
            return redirect('register')

        if Employee.objects.filter(email=email).exists():
            messages.error(request, 'Email already registered')
            return redirect('register')

        Employee.objects.create(
            emp_name=emp_name,
            email=email,
            password=hash_password(password),
            dept_id=dept_id,
            role_id=role_id,
            joining_date=date.today()
        )

        messages.success(request, 'Account created successfully! You can now log in.')
        return redirect('login')

    # Dropdowns for template
    departments = [
        (1, 'Engineering'), (2, 'Finance'), (3, 'Product Development'),
        (4, 'Manufacturing'), (5, 'Human Resources'), (6, 'Sales & Marketing'),
        (7, 'Customer Support'), (8, 'Operations')
    ]
    roles = [(1, 'Intern'), (2, 'Employee'), (3, 'Manager'), (4, 'Admin')]

    return render(request, 'register.html', {'departments': departments, 'roles': roles})


def login_view(request):
    if request.method == 'POST':
        email = request.POST['email']
        password = hash_password(request.POST['password'])

        try:
            emp = Employee.objects.get(email=email, password=password)
            request.session['employee_id'] = emp.emp_id
            request.session['employee_name'] = emp.emp_name
            messages.success(request, f'Welcome, {emp.emp_name}!')
            return redirect('home')
        except Employee.DoesNotExist:
            messages.error(request, 'Invalid email or password')
            return redirect('login')

    return render(request, 'login.html')


def logout_view(request):
    django_logout(request)
    request.session.flush()
    messages.success(request, 'You have been logged out.')
    return redirect('login')


def home(request):
    if 'employee_id' not in request.session:
        return redirect('login')

    emp_name = request.session.get('employee_name')
    context = {
        'emp_name': emp_name
    }
    return render(request, 'home.html', context)

def leave_balance_view(request):
    if 'employee_id' not in request.session:
        return redirect('login')
    
    try:
        current_employee = Employee.objects.get(emp_id=request.session['employee_id'])
    except Employee.DoesNotExist:
        return redirect('logout_view')

    all_leave_types = LeaveType.objects.all()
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
        return redirect('logout_view')
    leave_history = LeaveRequest.objects.filter(employee=current_employee).order_by('-applied_on')

    context = {
        'leave_history': leave_history
    }
    return render(request, 'leave_history.html', context)
