from django.db import models

class Employee(models.Model):
    emp_id = models.AutoField(primary_key=True)
    emp_name = models.CharField(max_length=100)
    email = models.CharField(max_length=100, unique=True)
    password = models.CharField(max_length=255)
    dept_id = models.IntegerField(null=True, blank=True)
    role_id = models.IntegerField(null=True, blank=True)
    joining_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'employee'
        managed = True  # <-- IMPORTANT: Django can create/alter tables if needed

    def __str__(self):
        return self.emp_name

