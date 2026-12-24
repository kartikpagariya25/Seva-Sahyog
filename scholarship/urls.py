from django.urls import path

from scholarship import views

urlpatterns = [
    path("", views.home, name="apply-home"),
    path("start/<int:scheme_id>/", views.start, name="apply-start"),
    path("<int:pk>/", views.application, name="apply-detail"),
    path("<int:pk>/withdraw/", views.withdraw, name="apply-withdraw"),
    path("instalment/<int:pk>/receipt/", views.receipt, name="apply-receipt"),
]
