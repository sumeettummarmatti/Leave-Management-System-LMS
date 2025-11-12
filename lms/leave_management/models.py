
from django.db import models
from accounts.models import Employee 

STATUS_CHOICES = (
    ('Pending', 'Pending'),
    ('Approved', 'Approved'),
    ('Rejected', 'Rejected'),
    ('CancelRequested', 'CancelRequested'),
    ('Cancelled', 'Cancelled'),
)

class LeaveType(models.Model):
    leave_type_id = models.AutoField(primary_key=True)
    leave_name = models.CharField(max_length=100)
    max_days = models.IntegerField(default=10)
    role_id = models.IntegerField(default=1)

    def __str__(self):
        return self.leave_name
    
    class Meta:
        db_table = 'leave_type'   

class LeaveRequest(models.Model):
    leave_id = models.AutoField(primary_key=True)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, db_column='emp_id')
    leave_type = models.ForeignKey(LeaveType, on_delete=models.SET_NULL, null=True, db_column='leave_type_id')
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField(blank=True, null=True)
    # status = models.CharField(max_length=20, default='Pending')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Pending')
    manager = models.ForeignKey(
        'accounts.Employee',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='decisions',
        db_column='manager_emp_id'
    )
    manager_comment = models.TextField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    applied_on = models.DateTimeField(auto_now_add=True)
    cancellation_reason = models.TextField(null=True, blank=True)

    @property
    def total_days(self):
        """Calculates the duration of the leave request."""
        if self.start_date and self.end_date:
            return (self.end_date - self.start_date).days + 1
        return 0

    def __str__(self):
        return f"{self.employee.emp_name} - {self.leave_type.leave_name}"

    class Meta:
        db_table = 'leave_request'