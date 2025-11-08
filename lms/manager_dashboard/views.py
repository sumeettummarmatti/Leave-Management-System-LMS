# manager_dashboard/views.py
from django.shortcuts import render, redirect
from accounts.models import Employee
from leave_management.models import LeaveType, LeaveRequest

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