import re

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from core import identity, roles
from core.files import clean_upload
from core.limits import client_ip
from core.mail import notify
from core.models import AccessLog, ConsentRecord, SevaSettings, User
from education.models import age_on
from scholarship.models import Application, ApplicationDocument, Assessment, Revision
from scholarship.workflow import EDITABLE_BY_APPLICANT, change_status, send_result
from support import services as tickets

S = Application.Status
ID_PREFIXES = {"applicant": "Applicant", "father": "Father", "mother": "Mother", "guardian": "Guardian"}
STUDENT_FIELDS = (
    "full_name", "email", "mobile", "date_of_birth", "gender", "applicant_id_type",
    "current_address", "permanent_address", "district", "state", "pincode",
    "college_name", "college_email", "college_address", "department", "course_name", "year_of_study",
    "course_duration_years", "tenth_percentage", "twelfth_percentage", "annual_college_fee", "fee_paid",
    "father_status", "father_name", "father_mobile", "father_occupation", "father_annual_income", "father_id_type",
    "mother_status", "mother_name", "mother_mobile", "mother_occupation", "mother_annual_income", "mother_id_type",
    "guardian_name", "guardian_relation", "guardian_mobile", "guardian_id_type",
    "source_of_income", "income_details", "annual_family_income", "family_members",
    "is_orphan", "is_single_parent", "is_differently_abled", "has_parent_disability", "lost_earner_to_illness", "reason",
)
SPECIAL_FIELDS = ("is_orphan", "is_single_parent", "is_differently_abled", "has_parent_disability", "lost_earner_to_illness")
REQUIRED = (
    "full_name", "email", "mobile", "date_of_birth", "gender", "applicant_id_type", "current_address", "district",
    "state", "pincode", "college_name", "college_email", "college_address", "department", "course_name",
    "year_of_study", "course_duration_years", "twelfth_percentage", "annual_college_fee", "father_status",
    "mother_status", "source_of_income", "annual_family_income", "reason",
)
MOBILE_FIELDS = ("mobile", "father_mobile", "mother_mobile", "guardian_mobile")


def label(field: str) -> str:
    return str(Application._meta.get_field(field).verbose_name).capitalize()


def lock(app) -> Application:
    return Application.objects.select_for_update().get(pk=app.pk)


def guardian_needed(app) -> bool:
    statuses = (app.father_status, app.mother_status)
    return all(statuses) and "Living" not in statuses


def is_minor(app) -> bool:
    return bool(app.date_of_birth) and age_on(app.date_of_birth) < 18


def required_documents(app) -> list[str]:
    needed = [d.document_type for d in app.scheme.documents.all() if d.mandatory]
    if app.fee_paid:
        needed.append("Fee Payment Receipt")
    for prefix, name in (("father", "Father"), ("mother", "Mother")):
        if getattr(app, f"{prefix}_status") == "Living":
            needed.append(f"{name} ID Proof")
    if guardian_needed(app):
        needed.append("Guardian ID Proof")
    if any(getattr(app, field) for field in SPECIAL_FIELDS):
        needed.append("Special Consideration Certificate")
    return list(dict.fromkeys(needed))


def missing_items(app) -> list[str]:
    missing = [label(f) for f in REQUIRED if getattr(app, f) in (None, "")]
    if not app.applicant_id_enc:
        missing.append("Your government ID number")
    for prefix, name in (("father", "Father"), ("mother", "Mother")):
        status = getattr(app, f"{prefix}_status")
        if status and not getattr(app, f"{prefix}_name"):
            missing.append(f"{name}'s name")
        if status == "Living":
            for suffix, text in (("mobile", "mobile number"), ("occupation", "occupation"), ("id_enc", "government ID number")):
                if not getattr(app, f"{prefix}_{suffix}"):
                    missing.append(f"{name}'s {text}")
    if guardian_needed(app) or is_minor(app):
        if not app.guardian_name:
            missing.append("Guardian's name")
        if not app.guardian_mobile:
            missing.append("Guardian's mobile number")
    if guardian_needed(app) and not app.guardian_id_enc:
        missing.append("Guardian's government ID number")
    uploaded = set(app.documents.exclude(status__in=["Superseded", "Rejected"]).values_list("document_type", flat=True))
    missing += [f"Document: {name}" for name in required_documents(app) if name not in uploaded]
    return missing


def review_points(app) -> str:
    points = []
    scheme = app.scheme
    if scheme.min_percentage and (app.twelfth_percentage or 0) < scheme.min_percentage:
        points.append(f"12th percentage is below the scheme minimum of {scheme.min_percentage:g}%.")
    if scheme.max_family_income and (app.annual_family_income or 0) > scheme.max_family_income:
        points.append("Family income is above the scheme limit.")
    others = Application.objects.exclude(user_id=app.user_id)
    for field, text in (("applicant_id_hash", "government ID"), ("mobile", "mobile number")):
        value = getattr(app, field)
        if value:
            found = [str(o.number or f"draft {o.pk}") for o in others.filter(**{field: value})[:5]]
            if found:
                points.append(f"Same {text} used in: {', '.join(found)}.")
    return "\n".join(points)


def validate_values(app) -> None:
    errors = []
    for field in MOBILE_FIELDS:
        value = re.sub(r"[\s-]", "", getattr(app, field) or "")
        if value and not re.fullmatch(r"(\+91)?[6-9][0-9]{9}", value):
            errors.append(f"{label(field)} must be a 10 digit Indian mobile number.")
        setattr(app, field, value)
    for field in ("email", "college_email"):
        if getattr(app, field):
            try:
                validate_email(getattr(app, field))
            except ValidationError:
                errors.append(f"{label(field)} is not a valid email address.")
    if app.pincode and not re.fullmatch(r"[1-9][0-9]{5}", app.pincode):
        errors.append("PIN code must be 6 digits.")
    if app.date_of_birth and app.date_of_birth >= timezone.localdate():
        errors.append("Date of birth must be in the past.")
    for field in ("tenth_percentage", "twelfth_percentage"):
        value = getattr(app, field)
        if value is not None and not 0 <= value <= 100:
            errors.append(f"{label(field)} must be between 0 and 100.")
    for field in ("annual_college_fee", "father_annual_income", "mother_annual_income", "annual_family_income"):
        value = getattr(app, field)
        if value is not None and value < 0:
            errors.append(f"{label(field)} cannot be negative.")
    if errors:
        raise ValidationError(errors)


def apply_id_numbers(app, numbers: dict) -> None:
    for prefix, name in ID_PREFIXES.items():
        raw = (numbers.get(prefix) or "").strip()
        if not raw:
            continue
        id_type = getattr(app, f"{prefix}_id_type")
        value = identity.clean_id(id_type, raw, name)
        setattr(app, f"{prefix}_id_enc", identity.encrypt(value))
        setattr(app, f"{prefix}_id_last4", value[-4:])
        setattr(app, f"{prefix}_id_hash", identity.fingerprint(id_type, value))


def keep_previous(app, before, user) -> None:
    if before.status == S.DRAFT:
        return
    fields = [*STUDENT_FIELDS, *(f"{p}_id_{part}" for p in ID_PREFIXES for part in ("enc", "last4"))]
    previous = {f: str(getattr(before, f)) for f in fields if getattr(before, f) != getattr(app, f) and getattr(before, f) not in (None, "")}
    if previous:
        Revision.objects.create(application=app, changed_by=user, previous=previous)


def ensure_editable(app, user) -> None:
    if app.user_id != user.pk:
        raise PermissionDenied
    if app.status not in EDITABLE_BY_APPLICANT:
        raise ValidationError("This application is being reviewed and cannot be changed now.")


@transaction.atomic
def save_application(user, values: dict, numbers: dict, app=None, scheme=None) -> Application:
    if app is None:
        User.objects.select_for_update().get(pk=user.pk)
        if not scheme.is_accepting():
            raise ValidationError("This scheme is not accepting applications.")
        existing = Application.objects.filter(user=user, scheme=scheme).exclude(status=S.WITHDRAWN).first()
        if existing:
            return existing
        app = Application(user=user, scheme=scheme, email=user.email, full_name=user.full_name)
        before = None
    else:
        app = lock(app)
        ensure_editable(app, user)
        before = Application.objects.get(pk=app.pk)
    for field in STUDENT_FIELDS:
        if field in values:
            value = values[field]
            if value is None and Application._meta.get_field(field).get_internal_type() in ("CharField", "TextField", "EmailField"):
                value = ""
            setattr(app, field, value)
    apply_id_numbers(app, numbers)
    validate_values(app)
    app.save()
    if not app.number:
        app.number = f"SSF-APP-{timezone.localdate().year}-{app.pk:05d}"
        app.save(update_fields=["number"])
    if before:
        keep_previous(app, before, user)
    return app


@transaction.atomic
def add_document(app, user, document_type: str, upload) -> None:
    app = lock(app)
    ensure_editable(app, user)
    if document_type not in dict(ApplicationDocument._meta.get_field("document_type").choices):
        raise ValidationError("Unknown document type.")
    content = clean_upload(upload)
    if document_type != "Other":
        app.documents.filter(document_type=document_type).exclude(status="Superseded").update(status="Superseded")
    ApplicationDocument.objects.create(application=app, document_type=document_type, file=content, original_name=upload.name[-200:])


@transaction.atomic
def submit(request, app, consent: bool, guardian_consent: bool) -> None:
    app = lock(app)
    if app.user_id != request.user.pk:
        raise PermissionDenied
    if app.status != S.DRAFT:
        raise ValidationError("This application has already been submitted.")
    if not app.scheme.is_accepting():
        raise ValidationError("This scheme is not accepting applications.")
    missing = missing_items(app)
    if missing:
        raise ValidationError(["Please complete these before submitting:", *missing])
    if not consent:
        raise ValidationError("Please accept the consent statement.")
    minor = is_minor(app)
    if minor and not guardian_consent:
        raise ValidationError("A parent or guardian must give consent for applicants under 18.")
    settings = SevaSettings.load()
    ConsentRecord.objects.create(
        user=request.user, purpose="Scholarship application", reference=app.number, consent_version=settings.consent_version,
        consent_text="\n".join([settings.consent_text] + ([settings.guardian_consent_text] if minor else [])),
        guardian_name=app.guardian_name if minor else "", ip_address=client_ip(request),
    )
    app.consent_given, app.guardian_consent_given = True, minor
    app.submitted_on = timezone.now()
    app.review_notes = review_points(app)
    app.save()
    change_status(app, S.SUBMITTED, request.user, "Submitted by applicant")
    notify(app.email, "We received your scholarship application", [
        f"Dear {app.full_name},", f"Your application {app.number} has been received. Our team will check your documents.",
        "You will get an email when there is a result or if we need something from you.",
    ], f"/apply/{app.pk}/")


@transaction.atomic
def resubmit(app, user) -> None:
    app = lock(app)
    if app.user_id != user.pk:
        raise PermissionDenied
    if app.status != S.ACTION:
        raise ValidationError("There is nothing to send back right now.")
    missing = missing_items(app)
    if missing:
        raise ValidationError(["Please complete these first:", *missing])
    app.review_notes = review_points(app)
    app.save(update_fields=["review_notes"])
    change_status(app, S.VERIFYING, user, "Applicant sent the requested changes")
    for ticket in app.tickets.filter(status="Awaiting Applicant"):
        tickets.add_message(ticket, user, "I have updated my application.", from_staff=False)


@transaction.atomic
def withdraw(app, user) -> None:
    app = lock(app)
    if app.user_id != user.pk:
        raise PermissionDenied
    change_status(app, S.WITHDRAWN, user, "Withdrawn by applicant")


def _staff_app(app, user, allowed=roles.VERIFIERS) -> Application:
    roles.require(user, *allowed)
    return lock(app)


@transaction.atomic
def start_verification(app, user) -> None:
    app = _staff_app(app, user)
    app.assigned_to = app.assigned_to or user
    change_status(app, S.VERIFYING, user)


@transaction.atomic
def check_document(app, user, document_id, status: str, remarks: str) -> None:
    app = _staff_app(app, user)
    if app.status in (S.DRAFT, S.WITHDRAWN, S.REJECTED):
        raise ValidationError(f"Documents cannot be checked while the application is {app.status}.")
    if status not in ("Verified", "Rejected"):
        raise ValidationError("Choose Verified or Rejected.")
    remarks = (remarks or "").strip()[:300]
    if status == "Rejected" and not remarks:
        raise ValidationError("Add a remark so the applicant knows what to fix.")
    document = app.documents.exclude(status="Superseded").filter(pk=document_id).first()
    if not document:
        raise ValidationError("That document is no longer current.")
    document.status, document.remarks = status, remarks
    document.verified_by, document.verified_on = user, timezone.now()
    document.save()


@transaction.atomic
def mark_verified(app, user) -> None:
    app = _staff_app(app, user)
    missing = missing_items(app)
    if missing:
        raise ValidationError(["Still missing:", *missing])
    unchecked = [d.document_type for d in app.current_documents() if d.status != "Verified"]
    if unchecked:
        raise ValidationError(f"Check these documents first: {', '.join(unchecked)}")
    change_status(app, S.VERIFIED, user, "All documents verified")


@transaction.atomic
def raise_query(app, user, subject: str, message: str):
    app = _staff_app(app, user)
    if not (subject or "").strip() or not (message or "").strip():
        raise ValidationError("Add a subject and a message.")
    if app.status != S.ACTION:
        change_status(app, S.ACTION, user, subject)
    return tickets.create_ticket(user, subject, "Document Issue", message, app.user, app, from_staff=True)


@transaction.atomic
def schedule_assessment(app, user, assessment_type: str, scheduled_on) -> None:
    app = _staff_app(app, user)
    if app.status not in (S.VERIFIED, S.INTERVIEW, S.VISIT):
        raise ValidationError("Verify the documents before scheduling an interview or visit.")
    if not scheduled_on or assessment_type not in dict(Assessment.TYPES):
        raise ValidationError("Choose the type, date and time.")
    Assessment.objects.create(application=app, assessment_type=assessment_type, scheduled_on=scheduled_on, assigned_to=user)
    if assessment_type in (S.INTERVIEW, S.VISIT):
        change_status(app, assessment_type, user)
        when = timezone.localtime(scheduled_on).strftime("%d %b %Y at %I:%M %p")
        notify(app.email, f"{assessment_type} scheduled for your scholarship application", [
            f"Dear {app.full_name},", f"Your {assessment_type.lower()} is scheduled on {when}.", "Please keep your original documents ready.",
        ], f"/apply/{app.pk}/")


@transaction.atomic
def decide(app, user, decision: str, note: str) -> None:
    app = _staff_app(app, user, roles.DECIDERS)
    if decision not in (S.SELECTED, S.REJECTED):
        raise ValidationError("Choose Selected or Rejected.")
    note = (note or "").strip()
    if decision == S.REJECTED and not note:
        raise ValidationError("Write a short reason. The applicant will see it.")
    app.decision_note = note
    change_status(app, decision, user, note)
    send_result(app)


@transaction.atomic
def reopen(app, user) -> None:
    app = _staff_app(app, user, roles.DECIDERS)
    app.decision_note = ""
    change_status(app, S.VERIFYING, user, "Reopened")


def reveal_id(request, app, prefix: str) -> str:
    roles.require(request.user, *roles.VERIFIERS)
    if prefix not in ID_PREFIXES:
        raise PermissionDenied
    AccessLog.objects.create(user=request.user, record=app.number, field=f"{ID_PREFIXES[prefix]} ID number", ip_address=client_ip(request))
    return identity.decrypt(getattr(app, f"{prefix}_id_enc"))
