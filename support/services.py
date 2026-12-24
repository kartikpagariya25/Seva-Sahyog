from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from core.files import clean_upload
from core.mail import notify
from support.models import CATEGORIES, Message, Ticket


@transaction.atomic
def create_ticket(user, subject, category, message, raised_for, application=None, from_staff=False, upload=None) -> Ticket:
    subject = (subject or "").strip()
    if not subject or not (message or "").strip():
        raise ValidationError("Add a subject and a message.")
    if category not in dict(CATEGORIES):
        raise ValidationError("Choose a category from the list.")
    ticket = Ticket.objects.create(
        subject=subject[:140], category=category, raised_by=user, raised_for=raised_for, application=application,
        status=Ticket.Status.AWAITING_APPLICANT if from_staff else Ticket.Status.OPEN,
    )
    ticket.number = f"SSF-TKT-{timezone.localdate().year}-{ticket.pk:05d}"
    ticket.save(update_fields=["number"])
    add_message(ticket, user, message, from_staff=from_staff, upload=upload, status=ticket.status)
    return ticket


@transaction.atomic
def add_message(ticket, user, message, from_staff, upload=None, internal=False, status=None) -> None:
    message = (message or "").strip()
    if not message:
        raise ValidationError("Write a message.")
    if not from_staff and ticket.status == Ticket.Status.CLOSED:
        raise ValidationError("This ticket is closed. Please raise a new one.")
    attachment = clean_upload(upload, required=False)
    Message.objects.create(ticket=ticket, sender=user, from_staff=from_staff, message=message[:5000], attachment=attachment or "", internal=internal)
    if not internal:
        ticket.status = status or (Ticket.Status.AWAITING_APPLICANT if from_staff else Ticket.Status.AWAITING_STAFF)
    ticket.save()
    if from_staff and not internal:
        notify(ticket.raised_for.email, f"Update on your ticket {ticket.number}", [ticket.subject, message], f"/support/{ticket.pk}/")


def set_status(ticket, status: str) -> None:
    if status not in ("Resolved", "Closed", "Open"):
        raise ValidationError("Unknown status.")
    ticket.status = status
    ticket.save()
