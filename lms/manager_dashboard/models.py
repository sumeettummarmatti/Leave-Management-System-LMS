# manager_dashboard/models.py
from django.db import models


class Department(models.Model):
    dept_id = models.AutoField(primary_key=True)
    dept_name = models.CharField(max_length=100)

    def __str__(self):
        return self.dept_name
    
    class Meta:
        db_table = 'department'
        managed = True 

class Role(models.Model):
    role_id = models.AutoField(primary_key=True)
    role_name = models.CharField(max_length=100)

    def __str__(self):
        return self.role_name
    
    class Meta:
        db_table = 'role'
        managed = True