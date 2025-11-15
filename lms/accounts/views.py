from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import logout as django_logout
from .models import Employee
from datetime import date, datetime
import hashlib
from leave_management.models import LeaveType, LeaveRequest
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.views.decorators.http import require_http_methods
from django.utils.dateparse import parse_date
from .password_policy import validate_password_against_policy  # add this import
from .models import PasswordPolicy
from .utils import mark_user_logged_in, mark_user_logged_out, is_user_logged_in_elsewhere, clear_expired_session_cache
from .lockout_helpers import check_account_lockout, record_failed_attempt, clear_failed_attempts, get_remaining_attempts
from django.contrib.messages import get_messages
import logging
import os

#Configure Logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(log_dir, exist_ok=True)

log_filename = os.path.join(log_dir, f"lms_log_{datetime.now().strftime('%Y%m%d')}.log")
file_handler = logging.FileHandler(log_filename, mode='a', encoding='utf-8')


formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
file_handler.setFormatter(formatter)

if not logger.handlers:
    logger.addHandler(file_handler)

# Optional: simple hashing
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def landing_page(request):
    """Landing page with About Us section"""
    return render(request, 'landing.html')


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
        logger.info(f"Login attempt for email: {email}")
        password = hash_password(request.POST['password'])

        # Check if account is locked (Story 4.6)
        is_locked, remaining_minutes = check_account_lockout(email)
        if is_locked:
            # Clear any existing session cache for locked accounts to prevent duplicate login messages
            mark_user_logged_out(email)
            logger.warning(f"Login attempt blocked - account locked for {email}. Remaining: {remaining_minutes} minutes")
            messages.error(request, f'Account is locked due to too many failed login attempts. Please try again in {remaining_minutes} minute(s).')
            return redirect('login')

        try:
            emp = Employee.objects.get(email=email, password=password)
            logger.info(f"User {email} found in database")

            # Clear failed attempts on successful login (Story 4.6)
            clear_failed_attempts(email)

            # Ensure session key exists
            if not request.session.session_key:
                request.session.create()

            # Clear expired session cache (for session timeout feature)
            clear_expired_session_cache(email)

            # Check if already logged in elsewhere
            if is_user_logged_in_elsewhere(email, request.session.session_key):
                logger.warning(f"Duplicate login detected for {email}")
                messages.error(request, 'This account is already logged in on another device.')
                return redirect('login')

            # Normal login flow
            request.session['employee_id'] = emp.emp_id
            request.session['employee_name'] = emp.emp_name
            request.session['role_id'] = emp.role_id
            # Set session expiry to match SESSION_COOKIE_AGE (2 minutes default)
            request.session.set_expiry(settings.SESSION_COOKIE_AGE)
            request.session.save()

            mark_user_logged_in(email, request.session.session_key)
            logger.info(f"User {email} logged in successfully")

            messages.success(request, f'Welcome, {emp.emp_name}!')
            return redirect('home')

        except Employee.DoesNotExist:
            # Record failed login attempt (Story 4.6)
            record_failed_attempt(email)
            remaining = get_remaining_attempts(email)
            logger.error(f"Failed login attempt for {email}. Remaining attempts: {remaining}")
            
            # Check if account is now locked after this failed attempt
            is_locked, remaining_minutes = check_account_lockout(email)
            if is_locked:
                messages.error(request, f'Account has been locked due to too many failed login attempts. Please try again in {remaining_minutes} minute(s).')
            else:
                messages.error(request, f'Invalid email or password. {remaining} attempt(s) remaining before account lockout.')
            return redirect('login')

    return render(request, 'login.html')



def logout_view(request):
    email = None
    if 'employee_id' in request.session:
        emp_id = request.session.get('employee_id')
        emp = Employee.objects.filter(emp_id=emp_id).first()
        if emp:
            email = emp.email
    
    logger.info(f"Logout attempt for {email or 'Unknown user'}")

    django_logout(request)
    request.session.flush()

    if email:
        from .utils import mark_user_logged_out
        mark_user_logged_out(email)
        logger.info(f"User {email} logged out successfully")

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
