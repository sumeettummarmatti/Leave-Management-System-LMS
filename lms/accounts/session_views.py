"""
Session Timeout Configuration Views - Story 4.7
"""

from django.conf import settings
from django.contrib import messages
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods

from .models import Employee


@require_http_methods(["GET", "POST"])
def configure_session_timeout(request):
    """Admin view to configure session timeout in minutes."""
    if "employee_id" not in request.session:
        return redirect("login")

    try:
        current_employee = Employee.objects.get(emp_id=request.session["employee_id"])
    except Employee.DoesNotExist:
        return redirect("logout")

    if current_employee.role_id != 4:
        messages.error(request, "Access denied. Only HR can configure session timeout.")
        return redirect("home")

    current_timeout_minutes = max(settings.SESSION_COOKIE_AGE // 60, 1)

    if request.method == "POST":
        raw_value = (request.POST.get("timeout_minutes") or "").strip()
        try:
            timeout_minutes = int(raw_value)
            if timeout_minutes < 1:
                raise ValueError
        except (TypeError, ValueError):
            messages.error(request, "Timeout must be a positive integer (minutes).")
        else:
            timeout_seconds = timeout_minutes * 60
            settings.SESSION_COOKIE_AGE = timeout_seconds
            request.session.set_expiry(timeout_seconds)
            messages.success(request, "Session timeout updated successfully!")
            return redirect("configure_session_timeout")

    context = {
        "emp_name": current_employee.emp_name,
        "current_timeout_minutes": current_timeout_minutes,
    }
    return render(request, "configure_session_timeout.html", context)
