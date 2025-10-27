from django.urls import path
from . import views

urlpatterns = [
    path('register/', views.register, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('home/', views.home, name='home'),
    path('my-balance/', views.leave_balance_view, name='leave_balance'),
    path('my-history/', views.leave_history_view, name='leave_history')
]
