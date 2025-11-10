# manager_dashboard/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('team-balances/', views.team_balances_view, name='team_balances'),
    path('team-calendar/', views.team_calendar_view, name='team_calendar'),
]