from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import logout as django_logout
from .models import Employee
from datetime import date
import hashlib
from leave_management.models import LeaveType, LeaveRequest
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.views.decorators.http import require_http_methods
from django.utils.dateparse import parse_date
from .password_policy import validate_password_against_policy  # add this import
from .models import PasswordPolicy
from .utils import mark_user_logged_in, mark_user_logged_out, is_user_logged_in_elsewhere
from django.contrib.messages import get_messages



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

        # --- Password policy validation ---
        try:
            validate_password_against_policy(password)
        except Exception as e:
            # e.messages is a list of strings → join them
            messages.error(request, "Password validation failed: " + " ".join(e.messages))
            return redirect('register')

        # --- Everything okay, create employee ---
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
    roles = [(1, 'Intern'), (2, 'Manager'), (3, 'Developer'), (4, 'HR')]

    return render(request, 'register.html', {'departments': departments, 'roles': roles})



def login_view(request):

    storage = get_messages(request)
    for _ in storage:
        pass 

    if request.method == 'POST':
        email = request.POST['email']
        password = hash_password(request.POST['password'])

        try:
            emp = Employee.objects.get(email=email, password=password)

            # Ensure session key exists
            if not request.session.session_key:
                request.session.create()

            # Check if already logged in elsewhere
            if is_user_logged_in_elsewhere(email, request.session.session_key):
                messages.error(request, 'This account is already logged in on another device.')
                return redirect('login')

            # Normal login flow
            request.session['employee_id'] = emp.emp_id
            request.session['employee_name'] = emp.emp_name
            request.session['role_id'] = emp.role_id
            request.session.save()

            mark_user_logged_in(email, request.session.session_key)

            messages.success(request, f'Welcome, {emp.emp_name}!')
            return redirect('home')

        except Employee.DoesNotExist:
            messages.error(request, 'Invalid email or password')
            return redirect('login')

    return render(request, 'login.html')



def logout_view(request):
    email = None
    if 'employee_id' in request.session:
        emp_id = request.session.get('employee_id')
        emp = Employee.objects.filter(emp_id=emp_id).first()
        if emp:
            email = emp.email

    django_logout(request)
    request.session.flush()

    if email:
        from .utils import mark_user_logged_out
        mark_user_logged_out(email)

    messages.success(request, 'You have been logged out.')
    return redirect('login')



def home(request):
    if 'employee_id' not in request.session:
        return redirect('login')

    emp_name = request.session.get('employee_name')
    role_id = request.session.get('role_id')
    # According to postgresql.sql: 1=Developer, 2=Manager, 3=HR
    is_manager = (role_id == 2 or str(role_id) == '2')
    context = {
        'emp_name': emp_name,
        'is_manager': is_manager,
    }
    return render(request, 'home.html', context)

