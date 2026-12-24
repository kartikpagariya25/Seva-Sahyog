from decimal import Decimal, InvalidOperation

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from core import roles
from core.files import clean_upload
from core.mail import notify
from donors.models import Fund
from scholarship.models import Application, Instalment, Sanction
from scholarship.workflow import change_status

I = Instalment.Status


def amount_of(value) -> Decimal:
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValidationError("Enter a valid amount.") from None
    if not Decimal(0) < amount < Decimal(10**9):
        raise ValidationError("Amount must be more than zero.")
    return amount


@transaction.atomic
def create_sanction(user, app, fund, amount, rows: list[tuple]) -> Sanction:
    roles.require(user, *roles.DECIDERS)
    app = Application.objects.select_for_update().get(pk=app.pk)
    if app.status != Application.Status.SELECTED:
        raise ValidationError("Only a selected application can be sanctioned.")
    if app.sanctions.exclude(status="Cancelled").exists():
        raise ValidationError("This application already has a sanction.")
    fund = Fund.objects.select_for_update().get(pk=fund.pk)
    amount = amount_of(amount)
    if amount > fund.available():
        raise ValidationError(f"The fund has only ₹{fund.available():,.2f} available.")
    parts = [(amount_of(value), due) for value, due in rows if value and due]
    if not parts:
        raise ValidationError("Add at least one instalment with an amount and a due date.")
    if sum(value for value, _ in parts) != amount:
        raise ValidationError("Instalments must add up to the sanctioned amount.")
    sanction = Sanction.objects.create(application=app, fund=fund, amount=amount, created_by=user)
    sanction.number = f"SSF-SAN-{timezone.localdate().year}-{sanction.pk:05d}"
    sanction.save(update_fields=["number"])
    for value, due in parts:
        Instalment.objects.create(sanction=sanction, amount=value, due_date=due)
    change_status(app, Application.Status.SANCTIONED, user, f"Sanction {sanction.number}")
    return sanction


def _move(instalment, allowed: tuple, to_status, **values) -> Instalment:
    sanction = Sanction.objects.select_for_update().get(pk=instalment.sanction_id)
    if sanction.status == "Cancelled":
        raise ValidationError("This sanction is cancelled.")
    row = Instalment.objects.select_for_update().get(pk=instalment.pk)
    if row.status not in allowed:
        raise ValidationError(f"Instalment is {row.status}, so this step is not possible.")
    row.status = to_status
    for key, value in values.items():
        setattr(row, key, value)
    row.save()
    live = list(sanction.instalments.exclude(status=I.REVERSED))
    complete = live and all(i.status == I.CONFIRMED for i in live) and sum(i.amount for i in live) >= sanction.amount
    sanction.status = "Completed" if complete else "Active"
    sanction.save(update_fields=["status"])
    return row


@transaction.atomic
def approve(user, instalment) -> None:
    roles.require(user, *roles.FINANCE)
    if instalment.sanction.created_by_id == user.pk:
        raise PermissionDenied("The person who created the sanction cannot approve its payments.")
    _move(instalment, (I.PLANNED,), I.APPROVED, approved_by=user, approved_on=timezone.now())


@transaction.atomic
def mark_paid(user, instalment, reference: str, paid_on) -> None:
    roles.require(user, *roles.FINANCE)
    reference = (reference or "").strip()[:80]
    if not reference:
        raise ValidationError("Enter the payment reference.")
    paid_on = paid_on or timezone.localdate()
    if paid_on > timezone.localdate():
        raise ValidationError("Payment date cannot be in the future.")
    row = _move(instalment, (I.APPROVED,), I.PAID, payment_reference=reference, paid_on=paid_on)
    app = row.sanction.application
    notify(app.email, "A scholarship instalment was recorded as paid", [
        f"Dear {app.full_name},", f"An instalment of ₹{row.amount:,.2f} under {app.scheme} has been recorded as paid.",
        "Please upload the college fee receipt on the portal.",
    ], f"/apply/{app.pk}/")


@transaction.atomic
def attach_receipt(user, instalment, upload) -> None:
    if instalment.sanction.application.user_id != user.pk:
        roles.require(user, *roles.FINANCE, *roles.DECIDERS)
    _move(instalment, (I.PAID,), I.PAID, receipt=clean_upload(upload))


@transaction.atomic
def confirm_receipt(user, instalment) -> None:
    roles.require(user, *roles.FINANCE, *roles.DECIDERS)
    if not Instalment.objects.get(pk=instalment.pk).receipt:
        raise ValidationError("No receipt has been uploaded yet.")
    _move(instalment, (I.PAID,), I.CONFIRMED)


@transaction.atomic
def reverse(user, instalment, reason: str) -> None:
    roles.require(user, *roles.FINANCE)
    if not (reason or "").strip():
        raise ValidationError("Give a reason for the reversal.")
    _move(instalment, (I.APPROVED, I.PAID), I.REVERSED, remarks=reason.strip()[:300])


@transaction.atomic
def cancel(user, sanction, reason: str) -> None:
    roles.require(user, *roles.DECIDERS, *roles.FINANCE)
    sanction = Sanction.objects.select_for_update().get(pk=sanction.pk)
    if sanction.status != "Active":
        raise ValidationError("Only an active sanction can be cancelled.")
    if not (reason or "").strip():
        raise ValidationError("Give a reason for cancelling.")
    if sanction.instalments.filter(status__in=[I.PAID, I.CONFIRMED]).exists():
        raise ValidationError("Reverse the paid instalments before cancelling.")
    sanction.status, sanction.remarks = "Cancelled", reason.strip()
    sanction.save(update_fields=["status", "remarks"])
    change_status(sanction.application, Application.Status.SELECTED, user, f"Sanction {sanction.number} cancelled")
