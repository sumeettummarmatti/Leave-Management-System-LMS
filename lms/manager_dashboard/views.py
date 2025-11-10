# manager_dashboard/views.py
from django.shortcuts import render, redirect
from accounts.models import Employee
from leave_management.models import LeaveType, LeaveRequest
import calendar
from datetime import date, timedelta
from django.db.models import Q
from .models import Role

# --- Import from THIS app's models ---
from .models import Role 

def team_balances_view(request):
    if 'employee_id' not in request.session:
        return redirect('login')
    
    try:
        current_employee = Employee.objects.get(emp_id=request.session['employee_id'])
    except Employee.DoesNotExist:
        return redirect('logout_view')

    # --- PERMISSION CHECK (Corrected) ---
    try:
        # Get the role object by its ID
        user_role = Role.objects.get(role_id=current_employee.role_id)
    except Role.DoesNotExist:
        return redirect('home') # Role not found, send to home

    # Check the role's name
    if user_role.role_name not in ['Manager', 'Admin']:
        return redirect('home')

    # --- GET DATA FOR ALL EMPLOYEES ---
    team_members = Employee.objects.all().order_by('emp_name')
    
    team_balances_list = []
    for member in team_members:
        # --- This is the COPIED balance logic ---
        all_leave_types = LeaveType.objects.all()
        approved_requests = LeaveRequest.objects.filter(
            employee=member,
            status='Approved'
        )
        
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
        # --- End of COPIED logic ---
        
        team_balances_list.append({
            'name': member.emp_name,
            'balances': balances
        })
        
    context = {
        'team_list': team_balances_list
    }
    return render(request, 'team_balances.html', context)

def team_calendar_view(request):
    if 'employee_id' not in request.session:
        return redirect('login')

    try:
        current_employee = Employee.objects.get(emp_id=request.session['employee_id'])
    except Employee.DoesNotExist:
        return redirect('logout_view')

    # --- PERMISSION CHECK ---
    # We check the role from this app's models.py
    try:
        # We use the role_id from the Employee model
        user_role = Role.objects.get(role_id=current_employee.role_id)
    except Role.DoesNotExist:
        return redirect('home') # Role not found, send to home

    if user_role.role_name not in ['Manager', 'Admin']:
        return redirect('home')

    # --- 1. GET CURRENT MONTH/YEAR ---
    try:
        year = int(request.GET.get('year', date.today().year))
        month = int(request.GET.get('month', date.today().month))
    except ValueError:
        today = date.today()
        year = today.year
        month = today.month

    calendar_weeks = calendar.monthcalendar(year, month)
    month_name = calendar.month_name[month]

    # --- 2. GET RELEVANT LEAVE DATA ---
    start_of_month = date(year, month, 1)
    end_of_month = date(year, month, calendar.monthrange(year, month)[1])

    approved_leaves = LeaveRequest.objects.filter(
        status='Approved',
        start_date__lte=end_of_month,
        end_date__gte=start_of_month
    )

    # --- 3. PROCESS DATA FOR THE TEMPLATE ---
    leaves_by_day = {day: [] for day in range(1, 32)}

    for leave in approved_leaves:
        current_day = leave.start_date
        while current_day <= leave.end_date:
            if current_day.year == year and current_day.month == month:
                if leave.employee.emp_name not in leaves_by_day[current_day.day]:
                    leaves_by_day[current_day.day].append(leave.employee.emp_name)

            current_day += timedelta(days=1)
            if current_day > end_of_month: # Stop if we go past the end of the month
                break

    # --- 4. CREATE THE FINAL CALENDAR OBJECT ---
    calendar_weeks_with_leaves = []
    today = date.today()
    for week in calendar_weeks:
        new_week = []
        for day in week:
            if day == 0:
                new_week.append(None) 
            else:
                is_today = (year == today.year and month == today.month and day == today.day)
                new_week.append({
                    'day': day,
                    'leaves': leaves_by_day.get(day, []),
                    'is_today': is_today
                })
        calendar_weeks_with_leaves.append(new_week)

    # --- 5. NAVIGATION CONTEXT ---
    prev_month_date = date(year, month, 1) - timedelta(days=1)
    next_month_date = date(year, month, 28) + timedelta(days=4) # Go to next month

    context = {
        'calendar_weeks': calendar_weeks_with_leaves,
        'month_name': month_name,
        'current_year': year,
        'prev_year': prev_month_date.year,
        'prev_month': prev_month_date.month,
        'next_year': next_month_date.year,
        'next_month': next_month_date.month,
    }
    return render(request, 'team_calendar.html', context)