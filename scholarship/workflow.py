from django.core.exceptions import ValidationError

from core.mail import notify
from scholarship.models import Application, StatusLog

S = Application.Status

TRANSITIONS = {
    S.DRAFT: {S.SUBMITTED, S.WITHDRAWN},
    S.SUBMITTED: {S.VERIFYING, S.ACTION, S.REJECTED, S.WITHDRAWN},
    S.VERIFYING: {S.ACTION, S.VERIFIED, S.REJECTED, S.WITHDRAWN},
    S.ACTION: {S.VERIFYING, S.REJECTED, S.WITHDRAWN},
    S.VERIFIED: {S.ACTION, S.INTERVIEW, S.VISIT, S.SELECTED, S.REJECTED, S.WITHDRAWN},
    S.INTERVIEW: {S.ACTION, S.VISIT, S.SELECTED, S.REJECTED, S.WITHDRAWN},
    S.VISIT: {S.ACTION, S.INTERVIEW, S.SELECTED, S.REJECTED, S.WITHDRAWN},
    S.SELECTED: {S.SANCTIONED, S.REJECTED},
    S.SANCTIONED: {S.SELECTED},
    S.REJECTED: {S.VERIFYING},
    S.WITHDRAWN: set(),
}
EDITABLE_BY_APPLICANT = (S.DRAFT, S.ACTION)

RESULT_MAIL = {
    S.SELECTED: ("You have been selected for the scholarship", "We are glad to tell you that your application has been selected."),
    S.REJECTED: ("Result of your scholarship application", "We are sorry to tell you that your application was not selected this time."),
}


def change_status(app, to_status, user, note: str = "") -> None:
    if to_status == app.status:
        return
    if to_status not in TRANSITIONS.get(app.status, set()):
        raise ValidationError(f"An application cannot move from {app.status} to {to_status}.")
    StatusLog.objects.create(application=app, from_status=app.status, to_status=to_status, changed_by=user, note=note or "")
    app.status = to_status
    app.save(update_fields=["status", "decision_note", "assigned_to", "updated_at"])


def send_result(app) -> None:
    subject, opening = RESULT_MAIL[app.status]
    lines = [f"Dear {app.full_name},", opening, f"Application number: {app.number}"]
    if app.decision_note:
        lines.append(app.decision_note)
    notify(app.email, subject, lines, f"/apply/{app.pk}/")
