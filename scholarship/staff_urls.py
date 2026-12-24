from django.urls import path

from scholarship import staff_views as views

urlpatterns = [
    path("", views.home, name="staff-home"),
    path("applications/", views.applications, name="staff-applications"),
    path("applications/<int:pk>/", views.application, name="staff-application"),
    path("sanctions/", views.sanctions, name="staff-sanctions"),
    path("sanctions/<int:pk>/", views.sanction, name="staff-sanction"),
    path("tickets/", views.tickets, name="staff-tickets"),
    path("tickets/<int:pk>/", views.ticket, name="staff-ticket"),
    path("attendance/", views.attendance, name="staff-attendance"),
]
