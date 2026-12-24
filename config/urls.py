from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import include, path, reverse_lazy
from django.views.generic import TemplateView

from core import auth_views, views

admin.site.site_header = "Seva Sahayog"
admin.site.site_title = "Seva Sahayog"
admin.site.index_title = "Records"
admin.site.login = auth_views.sign_in

urlpatterns = [
    path("", views.home, name="home"),
    path("accounts/signup/", auth_views.signup, name="signup"),
    path("accounts/password/<uid>/<token>/", auth_views.set_password, name="set-password"),
    path("accounts/login/", auth_views.sign_in, name="login"),
    path("accounts/code/", auth_views.verify_code, name="verify-code"),
    path("accounts/logout/", auth_views.sign_out, name="logout"),
    path("accounts/continue/", auth_views.after_login, name="after-login"),
    path("accounts/reset/", auth.PasswordResetView.as_view(
        template_name="auth/reset.html", email_template_name="emails/reset.txt",
        subject_template_name="emails/reset_subject.txt", success_url=reverse_lazy("reset-sent"),
    ), name="reset"),
    path("accounts/reset/sent/", TemplateView.as_view(template_name="auth/reset_sent.html"), name="reset-sent"),
    path("files/<kind>/<int:pk>/", views.private_file, name="private-file"),
    path("apply/", include("scholarship.urls")),
    path("support/", include("support.urls")),
    path("staff/", include("scholarship.staff_urls")),
    path("admin/", admin.site.urls),
]
