from django.urls import path
from . import views

urlpatterns = [
    path('apply-leave/', views.apply_for_leave, name='apply_leave'),
    path('my-balance/', views.leave_balance_view, name='leave_balance'),
    path('my-history/', views.leave_history_view, name='leave_history'),
    path('manager/requests/', views.manager_pending_requests, name='manager_requests'),
    path('manager/requests/<int:leave_id>/approve/', views.approve_leave, name='approve_leave'),
    path('manager/requests/<int:leave_id>/reject/', views.reject_leave, name='reject_leave'),
]