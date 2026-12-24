from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.limits import too_many
from core.models import SevaSettings
from core.web import applicant_required, attempt
from scholarship import disbursal, services
from scholarship.forms import ApplicationForm, details
from scholarship.models import Application, Instalment, Sanction, Scheme
from scholarship.workflow import EDITABLE_BY_APPLICANT, TRANSITIONS


CONDITIONAL_DOCUMENTS = {
    "Fee Payment Receipt": "Needed if you have already paid the fee.",
    "Father ID Proof": "Needed if your father is living.",
    "Mother ID Proof": "Needed if your mother is living.",
    "Guardian ID Proof": "Needed only if neither parent is living.",
    "Special Consideration Certificate": "Needed if you ticked a special circumstance.",
}


def own(request, pk):
    return get_object_or_404(Application.objects.select_related("scheme"), pk=pk, user=request.user)


@applicant_required
def home(request):
    applications = request.user.applications.select_related("scheme")
    applied = {a.scheme_id for a in applications if a.status != "Withdrawn"}
    today = timezone.localdate()
    schemes = [s for s in Scheme.objects.filter(is_open=True) if s.is_accepting(today) and s.pk not in applied]
    sanctions = (
        Sanction.objects.filter(application__user=request.user).exclude(status="Cancelled")
        .select_related("application__scheme").prefetch_related("instalments")
    )
    return render(request, "apply/home.html", {"applications": applications, "schemes": schemes, "sanctions": sanctions})


@applicant_required
@require_POST
def start(request, scheme_id):
    scheme = get_object_or_404(Scheme, pk=scheme_id)
    created = []
    if attempt(request, lambda: created.append(services.save_application(request.user, {}, {}, scheme=scheme))):
        return redirect("apply-detail", created[0].pk)
    return redirect("apply-home")


def document_slots(app):
    required = services.required_documents(app)
    scheme_help = {d.document_type: d.help_text for d in app.scheme.documents.all()}
    help_text = CONDITIONAL_DOCUMENTS | {name: text for name, text in scheme_help.items() if text}
    current = list(app.current_documents())
    names = list(dict.fromkeys([*scheme_help, *CONDITIONAL_DOCUMENTS, *(d.document_type for d in current), "Other"]))
    return [
        {
            "name": name, "required": name in required, "help": help_text.get(name, ""),
            "documents": [d for d in current if d.document_type == name], "input": f"file__{i}",
        }
        for i, name in enumerate(names)
    ]


@applicant_required
def application(request, pk):
    app = own(request, pk)
    editable = app.status in EDITABLE_BY_APPLICANT
    form = ApplicationForm(instance=app)
    if request.method == "POST":
        if not editable:
            messages.error(request, "This application is being reviewed and cannot be changed now.")
            return redirect("apply-detail", pk)
        if too_many(request, "apply-save", 120):
            messages.error(request, "Too many attempts. Please try again in a while.")
            return redirect("apply-detail", pk)
        slots = document_slots(app)
        form = ApplicationForm(request.POST, instance=own(request, pk))
        if form.is_valid():
            saved = attempt(request, lambda: services.save_application(request.user, form.cleaned_data, form.numbers(), app=app))
            if saved:
                return after_save(request, app, slots)
        app = own(request, pk)
    return render(request, "apply/application.html", {
        "app": app, "form": form, "editable": editable, "slots": document_slots(app),
        "settings": SevaSettings.load(), "minor": services.is_minor(app),
        "summary": None if editable else details(app),
        "can_withdraw": Application.Status.WITHDRAWN in TRANSITIONS[app.status],
    })


def after_save(request, app, slots):
    clean = True
    for slot in slots:
        upload = request.FILES.get(slot["input"])
        if upload:
            clean &= attempt(request, lambda: services.add_document(app, request.user, slot["name"], upload), f"{slot['name']} uploaded.")
    app = own(request, app.pk)
    action = request.POST.get("action", "save")
    if clean and action == "submit":
        attempt(request, lambda: services.submit(
            request, app, "consent" in request.POST, "guardian_consent" in request.POST,
        ), "Your application has been submitted.")
    elif clean and action == "resubmit":
        attempt(request, lambda: services.resubmit(app, request.user), "Sent back for checking.")
    elif clean:
        messages.success(request, "Saved.")
    return redirect("apply-detail", app.pk)


@applicant_required
@require_POST
def withdraw(request, pk):
    app = own(request, pk)
    attempt(request, lambda: services.withdraw(app, request.user), "Application withdrawn.")
    return redirect("apply-home")


@applicant_required
@require_POST
def receipt(request, pk):
    instalment = get_object_or_404(Instalment.objects.select_related("sanction__application"), pk=pk, sanction__application__user=request.user)
    attempt(request, lambda: disbursal.attach_receipt(request.user, instalment, request.FILES.get("receipt")), "Receipt uploaded.")
    return redirect("apply-home")
