from django.urls import path

from support import views

urlpatterns = [
    path("", views.home, name="support-home"),
    path("<int:pk>/", views.ticket, name="support-ticket"),
]
