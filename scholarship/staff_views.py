from datetime import date

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from core import roles
from core.web import attempt, role_required
from donors.models import Fund
from education.models import Attendance, AttendanceEntry, Batch
from scholarship import disbursal, services
from scholarship.forms import details
from scholarship.models import Application, Assessment, Instalment, Sanction
from scholarship.workflow import TRANSITIONS
from support import services as ticket_services
from support.models import Ticket

staff_required = role_required(*roles.STAFF_ROLES)
S = Application.Status


def page_of(request, rows, size=25):
    return Paginator(rows, size).get_page(request.GET.get("page"))


def as_date(value):
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return None


@staff_required
def home(request):
    user = request.user
    context = {}
    if roles.has_role(user, *roles.APPLICATION_VIEWERS):
        counts = dict(Application.objects.exclude(status="Draft").values_list("status").annotate(n=Count("id")))
        context["counts"] = [(value, counts.get(value, 0)) for value in Application.Status.values if value != "Draft"]
        context["waiting"] = Application.objects.filter(status__in=["Submitted", "Under Verification"]).select_related("scheme").order_by("submitted_on")[:8]
    if roles.has_role(user, *roles.TICKET_AGENTS):
        context["open_tickets"] = Ticket.objects.filter(status__in=["Open", "Awaiting Staff"]).count()
    if roles.has_role(user, *roles.FINANCE):
        context["to_approve"] = Instalment.objects.filter(status="Planned", sanction__status="Active").count()
        context["to_pay"] = Instalment.objects.filter(status="Approved", sanction__status="Active").count()
    context["records"] = admin.site.get_app_list(request)
    return render(request, "staff/home.html", context)


@role_required(*roles.APPLICATION_VIEWERS)
def applications(request):
    rows = Application.objects.exclude(status="Draft").select_related("scheme", "assigned_to").order_by("-submitted_on")
    status, query = request.GET.get("status", ""), request.GET.get("q", "").strip()
    if status:
        rows = rows.filter(status=status)
    if query:
        rows = rows.filter(Q(full_name__icontains=query) | Q(number__icontains=query) | Q(mobile__icontains=query) | Q(college_name__icontains=query))
    return render(request, "staff/applications.html", {
        "page": page_of(request, rows), "status": status, "q": query,
        "statuses": [s for s in Application.Status.values if s != "Draft"],
    })


def changes(revision):
    for name, value in revision.previous.items():
        if name.endswith("_id_last4"):
            yield f"{services.ID_PREFIXES[name.removesuffix('_id_last4')]} ID number ending", value
        elif not name.endswith("_id_enc"):
            yield services.label(name), value


def allowed_steps(app) -> dict:
    moves = TRANSITIONS[app.status]
    return {
        "start": app.status == S.SUBMITTED,
        "check": app.status not in (S.WITHDRAWN, S.REJECTED),
        "verify": app.status == S.VERIFYING,
        "query": S.ACTION in moves or app.status == S.ACTION,
        "schedule": app.status in (S.VERIFIED, S.INTERVIEW, S.VISIT),
        "select": S.SELECTED in moves and app.status != S.SANCTIONED,
        "reject": S.REJECTED in moves,
        "reopen": app.status == S.REJECTED,
        "sanction": app.status == S.SELECTED,
    }


def staff_action(request, app):
    post, user = request.POST, request.user
    action = post.get("action")
    if action == "start":
        services.start_verification(app, user)
    elif action == "document":
        services.check_document(app, user, post.get("document"), post.get("status"), post.get("remarks"))
    elif action == "verified":
        services.mark_verified(app, user)
    elif action == "query":
        services.raise_query(app, user, post.get("subject"), post.get("message"))
    elif action == "schedule":
        when = parse_datetime(post.get("scheduled_on") or "")
        if when and timezone.is_naive(when):
            when = timezone.make_aware(when)
        services.schedule_assessment(app, user, post.get("assessment_type"), when)
    elif action == "assessment":
        save_assessment(request, app)
    elif action == "decide":
        services.decide(app, user, post.get("decision"), post.get("note"))
    elif action == "reopen":
        services.reopen(app, user)
    elif action == "sanction":
        fund = Fund.objects.filter(pk=post.get("fund") or None).first()
        if not fund:
            raise ValidationError("Choose a fund.")
        rows = [(post.get(f"amount_{i}"), as_date(post.get(f"due_{i}"))) for i in range(1, 5)]
        disbursal.create_sanction(user, app, fund, post.get("amount"), rows)
    else:
        raise ValidationError("Unknown action.")


def save_assessment(request, app):
    roles.require(request.user, *roles.VERIFIERS)
    item = get_object_or_404(app.assessments, pk=request.POST.get("assessment"))
    score = request.POST.get("score", "")
    if score and not (score.isdigit() and int(score) <= 10):
        raise ValidationError("Score must be between 0 and 10.")
    item.status = "Completed"
    item.score = int(score) if score else None
    item.recommendation = request.POST.get("recommendation", "")
    item.notes = request.POST.get("notes", "")
    item.full_clean(exclude=["attachment"])
    item.save()


@role_required(*roles.APPLICATION_VIEWERS)
def application(request, pk):
    app = get_object_or_404(Application.objects.exclude(status="Draft").select_related("scheme", "assigned_to"), pk=pk)
    revealed = {}
    if request.method == "POST":
        if request.POST.get("action") == "reveal":
            prefix = request.POST.get("prefix", "")
            revealed[prefix] = services.reveal_id(request, app, prefix)
        else:
            attempt(request, lambda: staff_action(request, app), "Done.")
            return redirect("staff-application", pk)
    sections = [
        (title, [(label, revealed.get(prefix, value) if prefix else value, prefix if prefix not in revealed else None) for label, value, prefix in rows])
        for title, rows in details(app)
    ]
    return render(request, "staff/application.html", {
        "app": app, "sections": sections, "documents": app.current_documents(),
        "old_documents": app.documents.filter(status="Superseded"),
        "history": app.history.select_related("changed_by"),
        "revisions": [(r, list(changes(r))) for r in app.revisions.select_related("changed_by")],
        "assessments": app.assessments.all(), "tickets": app.tickets.all(),
        "sanction": app.sanctions.exclude(status="Cancelled").first(), "funds": Fund.objects.all(),
        "missing": services.missing_items(app) if app.status in ("Under Verification", "Action Required") else [],
        "steps": allowed_steps(app), "assessment_types": [t for t, _ in Assessment.TYPES],
        "recommendations": [r for r, _ in Assessment.RECOMMENDATIONS], "slots": range(1, 5),
        "can_verify": roles.has_role(request.user, *roles.VERIFIERS),
        "can_decide": roles.has_role(request.user, *roles.DECIDERS),
    })


@role_required(*roles.SANCTION_VIEWERS)
def sanctions(request):
    rows = Sanction.objects.select_related("application__scheme", "fund").prefetch_related("instalments")
    return render(request, "staff/sanctions.html", {"page": page_of(request, rows)})


def sanction_action(request, sanction):
    post, user = request.POST, request.user
    action = post.get("action")
    if action == "cancel":
        return disbursal.cancel(user, sanction, post.get("reason"))
    row = get_object_or_404(sanction.instalments.select_related("sanction__application"), pk=post.get("instalment"))
    if action == "approve":
        disbursal.approve(user, row)
    elif action == "paid":
        disbursal.mark_paid(user, row, post.get("reference"), as_date(post.get("paid_on")))
    elif action == "receipt":
        disbursal.attach_receipt(user, row, request.FILES.get("receipt"))
    elif action == "confirm":
        disbursal.confirm_receipt(user, row)
    elif action == "reverse":
        disbursal.reverse(user, row, post.get("reason"))
    else:
        raise ValidationError("Unknown action.")


@role_required(*roles.SANCTION_VIEWERS)
def sanction(request, pk):
    item = get_object_or_404(Sanction.objects.select_related("application__scheme", "fund", "created_by"), pk=pk)
    if request.method == "POST":
        attempt(request, lambda: sanction_action(request, item), "Done.")
        return redirect("staff-sanction", pk)
    return render(request, "staff/sanction.html", {
        "sanction": item, "instalments": item.instalments.select_related("approved_by"),
        "can_pay": roles.has_role(request.user, *roles.FINANCE),
        "can_confirm": roles.has_role(request.user, *roles.FINANCE, *roles.DECIDERS),
        "made_by_me": item.created_by_id == request.user.pk, "today": timezone.localdate(),
    })


@role_required(*roles.TICKET_AGENTS)
def tickets(request):
    status = request.GET.get("status", "")
    rows = Ticket.objects.select_related("raised_for", "assigned_to")
    if status:
        rows = rows.filter(status=status)
    return render(request, "staff/tickets.html", {"page": page_of(request, rows), "status": status, "statuses": Ticket.Status.values})


@role_required(*roles.TICKET_AGENTS)
def ticket(request, pk):
    item = get_object_or_404(Ticket.objects.select_related("raised_for", "application"), pk=pk)
    if request.method == "POST":
        post = request.POST
        if post.get("action") == "status":
            attempt(request, lambda: ticket_services.set_status(item, post.get("status")), "Status updated.")
        else:
            item.assigned_to = item.assigned_to or request.user
            attempt(request, lambda: ticket_services.add_message(
                item, request.user, post.get("message"), from_staff=True,
                upload=request.FILES.get("attachment"), internal="internal" in post,
            ), "Saved.")
        return redirect("staff-ticket", pk)
    return render(request, "staff/ticket.html", {"ticket": item, "thread": item.messages.select_related("sender")})


def my_batches(user):
    rows = Batch.objects.select_related("centre").exclude(status="Completed")
    if not roles.has_role(user, roles.EDUCATION_ADMIN):
        rows = rows.filter(teacher=user)
    return rows


@role_required(*roles.TEACHING)
def attendance(request):
    batches = my_batches(request.user)
    source = request.POST if request.method == "POST" else request.GET
    chosen = source.get("batch", "")
    batch = batches.filter(pk=chosen).first() if chosen.isdigit() else batches.first()
    if chosen.isdigit() and not batch:
        raise PermissionDenied
    day = as_date(source.get("date")) or timezone.localdate()
    enrolments = batch.enrolments.filter(status="Active").select_related("learner") if batch else []
    record = Attendance.objects.filter(batch=batch, date=day).first() if batch else None
    if request.method == "POST" and batch:
        if day > timezone.localdate():
            messages.error(request, "Attendance cannot be marked for a future date.")
        else:
            save_attendance(request, batch, day, enrolments)
            messages.success(request, "Attendance saved.")
        return redirect(f"{request.path}?batch={batch.pk}&date={day.isoformat()}")
    present = set(record.entries.filter(present=True).values_list("learner_id", flat=True)) if record else set()
    return render(request, "staff/attendance.html", {
        "batches": batches, "batch": batch, "day": day, "record": record, "enrolments": enrolments, "present": present,
    })


@transaction.atomic
def save_attendance(request, batch, day, enrolments):
    record, _ = Attendance.objects.get_or_create(batch=batch, date=day, defaults={"marked_by": request.user})
    record.topic = request.POST.get("topic", "")[:200]
    record.save(update_fields=["topic"])
    here = set(request.POST.getlist("present"))
    for enrolment in enrolments:
        AttendanceEntry.objects.update_or_create(
            attendance=record, learner=enrolment.learner, defaults={"present": str(enrolment.learner_id) in here},
        )
