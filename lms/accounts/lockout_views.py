"""
Account Lockout Configuration Views - Story 4.6
"""

from django.shortcuts import render, redirect
from django.contrib import messages
from django.views.decorators.http import require_http_methods
from .models import Employee
from .lockout_policy import ACTIVE_LOCKOUT_POLICY


@require_http_methods(["GET", "POST"])
def configure_account_lockout(request):
    """Admin view to configure account lockout policy. Story 4.6"""
    if 'employee_id' not in request.session:
        return redirect('login')
    
    try:
        current_employee = Employee.objects.get(emp_id=request.session['employee_id'])
    except Employee.DoesNotExist:
        return redirect('logout')
    
    if current_employee.role_id != 4:
        messages.error(request, "Access denied. Only HR can configure account lockout policy.")
        return redirect('home')
    
    if request.method == 'POST':
        try:
            max_attempts = int(request.POST.get('max_failed_attempts', ACTIVE_LOCKOUT_POLICY.max_failed_attempts))
            lockout_duration = int(request.POST.get('lockout_duration_minutes', ACTIVE_LOCKOUT_POLICY.lockout_duration_minutes))
            
            if max_attempts < 1:
                messages.error(request, "Max failed attempts must be at least 1.")
            elif lockout_duration < 1:
                messages.error(request, "Lockout duration must be at least 1 minute.")
            else:
                ACTIVE_LOCKOUT_POLICY.max_failed_attempts = max_attempts
                ACTIVE_LOCKOUT_POLICY.lockout_duration_minutes = lockout_duration
                messages.success(request, "Account lockout policy updated successfully!")
                return redirect('configure_account_lockout')
        except ValueError:
            messages.error(request, "Invalid input. Please enter valid numbers.")
    
    context = {
        'emp_name': current_employee.emp_name,
        'current_max_attempts': ACTIVE_LOCKOUT_POLICY.max_failed_attempts,
        'current_lockout_duration': ACTIVE_LOCKOUT_POLICY.lockout_duration_minutes,
    }
    return render(request, 'configure_account_lockout.html', context)
