from django.conf import settings
from django.db import models

from core.files import private_path, private_storage
from core.models import permanent

CATEGORIES = [(c, c) for c in ("Application Query", "Document Issue", "Eligibility", "Disbursal Status", "Technical Problem", "Other")]


@permanent
class Ticket(models.Model):
    class Status(models.TextChoices):
        OPEN = "Open"
        AWAITING_APPLICANT = "Awaiting Applicant"
        AWAITING_STAFF = "Awaiting Staff"
        RESOLVED = "Resolved"
        CLOSED = "Closed"

    number = models.CharField(max_length=20, unique=True, null=True, editable=False)
    subject = models.CharField(max_length=140)
    category = models.CharField(max_length=30, choices=CATEGORIES)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)
    priority = models.CharField(max_length=10, choices=[(p, p) for p in ("Normal", "High", "Urgent")], default="Normal")
    raised_by = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", on_delete=models.PROTECT)
    raised_for = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="tickets", on_delete=models.PROTECT)
    application = models.ForeignKey("scholarship.Application", null=True, blank=True, related_name="tickets", on_delete=models.PROTECT)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, related_name="+", on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.number} · {self.subject}"


@permanent
class Message(models.Model):
    ticket = models.ForeignKey(Ticket, related_name="messages", on_delete=models.PROTECT)
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", on_delete=models.PROTECT)
    from_staff = models.BooleanField(default=False)
    message = models.TextField()
    attachment = models.FileField(upload_to=private_path, storage=private_storage, blank=True)
    internal = models.BooleanField("Internal note", default=False)
    sent_on = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sent_on", "pk"]
