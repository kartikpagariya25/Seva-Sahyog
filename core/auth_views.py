import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.models import Group
from django.contrib.auth.tokens import default_token_generator
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.encoding import force_bytes
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from core import roles
from core.forms import CodeForm, LoginForm, SignupForm
from core.limits import too_many
from core.mail import notify
from core.models import User

MAX_FAILURES = 5
LOCK_SECONDS = 300
CODE_SECONDS = 300


def password_link(user) -> str:
    return reverse("set-password", args=[urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)])


def signup(request):
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if too_many(request, "signup", 10):
            messages.error(request, "Too many attempts. Please try again in an hour.")
            return redirect("signup")
        email = form.cleaned_data["email"].lower()
        user = User.objects.filter(email__iexact=email).first()
        if not user:
            user = User.objects.create_user(email, full_name=form.cleaned_data["full_name"].strip(), is_active=False)
            user.groups.add(Group.objects.get_or_create(name=roles.APPLICANT)[0])
        if not user.has_usable_password():
            notify(email, "Set your Seva Sahayog password", [
                f"Dear {user.full_name},", "Open the link below to set your password and activate your account.",
                "The link works for 24 hours.",
            ], password_link(user))
        else:
            notify(email, "You already have a Seva Sahayog account", [
                "Someone tried to sign up with this email address.", "Sign in, or reset your password if you have forgotten it.",
            ], reverse("login"))
        return render(request, "auth/check_email.html", {"email": email})
    return render(request, "auth/signup.html", {"form": form})


@sensitive_post_parameters()
def set_password(request, uid, token):
    try:
        user = User.objects.get(pk=urlsafe_base64_decode(uid).decode())
    except (User.DoesNotExist, ValueError, UnicodeDecodeError):
        user = None
    if not user or not default_token_generator.check_token(user, token):
        return render(request, "auth/link_expired.html", status=400)
    form = SetPasswordForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        first_time = not user.has_usable_password()
        form.save()
        if first_time:
            user.is_active = True
        user.failed_logins, user.locked_until = 0, None
        user.save(update_fields=["is_active", "failed_logins", "locked_until"])
        messages.success(request, "Password saved. You can sign in now.")
        return redirect("login")
    return render(request, "auth/set_password.html", {"form": form})


@sensitive_post_parameters("password")
def sign_in(request):
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        account = User.objects.filter(email__iexact=email).first()
        if too_many(request, "login", 30, 600) or (account and account.locked_until and account.locked_until > timezone.now()):
            form.add_error(None, "Too many wrong attempts. Please wait 5 minutes.")
        else:
            user = authenticate(request, username=email, password=form.cleaned_data["password"])
            if user is None:
                register_failure(account)
                form.add_error(None, "Email or password is not correct.")
            else:
                User.objects.filter(pk=user.pk).update(failed_logins=0, locked_until=None)
                return start_session(request, user)
    return render(request, "auth/login.html", {"form": form})


def register_failure(account) -> None:
    if not account:
        return
    account.failed_logins += 1
    if account.failed_logins >= MAX_FAILURES:
        account.failed_logins = 0
        account.locked_until = timezone.now() + timedelta(seconds=LOCK_SECONDS)
    account.save(update_fields=["failed_logins", "locked_until"])


def needs_code(user) -> bool:
    return settings.TWO_FACTOR and (user.is_superuser or roles.has_role(user, *roles.TWO_FACTOR_ROLES))


def next_url(request) -> str:
    target = request.GET.get("next", "")
    if url_has_allowed_host_and_scheme(target, {request.get_host()}, require_https=request.is_secure()):
        return target
    return ""


def start_session(request, user):
    target = next_url(request)
    if not needs_code(user):
        login(request, user)
        return redirect(target or "after-login")
    code = f"{secrets.randbelow(10**6):06d}"
    request.session["otp"] = {
        "user": user.pk, "hash": salted_hmac("otp", code).hexdigest(), "tries": 0, "next": target,
        "expires": (timezone.now() + timedelta(seconds=CODE_SECONDS)).timestamp(),
    }
    notify(user.email, "Your Seva Sahayog sign-in code", [f"Your sign-in code is {code}.", "It is valid for 5 minutes."])
    return redirect("verify-code")


def verify_code(request):
    pending = request.session.get("otp")
    if not pending or pending["expires"] < timezone.now().timestamp() or pending["tries"] >= MAX_FAILURES:
        request.session.pop("otp", None)
        messages.error(request, "Please sign in again to get a new code.")
        return redirect("login")
    form = CodeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if constant_time_compare(salted_hmac("otp", form.cleaned_data["code"]).hexdigest(), pending["hash"]):
            user = User.objects.get(pk=pending["user"], is_active=True)
            request.session.pop("otp")
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            return redirect(pending["next"] or "after-login")
        pending["tries"] += 1
        request.session["otp"] = pending
        form.add_error("code", "That code is not correct.")
    return render(request, "auth/code.html", {"form": form})


@require_POST
def sign_out(request):
    logout(request)
    return redirect("home")


@login_required
def after_login(request):
    if roles.has_role(request.user, *roles.STAFF_ROLES):
        return redirect("staff-home")
    return redirect("apply-home")
