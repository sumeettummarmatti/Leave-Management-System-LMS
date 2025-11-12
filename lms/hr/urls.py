from django.urls import path
from . import views

urlpatterns = [
    path('', views.hr_dashboard, name='hr_dashboard'),
    path('approve/<int:leave_id>/', views.hr_approve_leave, name='hr_approve_leave'),
    path('reject/<int:leave_id>/', views.hr_reject_leave, name='hr_reject_leave'),
    path('set_quota/', views.set_leave_quota, name='hr_set_leave_quota'),
    path('leave_requests/', views.hr_leave_requests, name='hr_leave_requests'),
    path('reports/', views.hr_leave_reports, name='hr_leave_reports'),
    path('update-password-policy/', views.update_password_policy, name='update_password_policy'),
    path('metrics/', views.hr_metrics_view, name='hr_metrics'),
]
