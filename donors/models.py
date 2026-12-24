from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from core.models import PartnerOrganisation, permanent


class Donor(models.Model):
    TYPES = [(t, t) for t in ("Individual", "CSR", "Trust", "Other")]

    name = models.CharField("Donor name", max_length=180)
    donor_type = models.CharField("Type", max_length=20, choices=TYPES)
    organisation = models.ForeignKey(PartnerOrganisation, null=True, blank=True, on_delete=models.PROTECT)
    is_foreign = models.BooleanField("Foreign source (FCRA)", default=False)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    portal_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    pan_enc = models.TextField(blank=True, editable=False)
    pan_last4 = models.CharField("PAN ending in", max_length=4, blank=True, editable=False)
    address = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Fund(models.Model):
    name = models.CharField("Fund name", max_length=140, unique=True)
    donor = models.ForeignKey(Donor, null=True, blank=True, verbose_name="Main donor", on_delete=models.PROTECT)
    is_fcra = models.BooleanField("Foreign contribution fund", default=False)
    purpose = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def received(self) -> Decimal:
        return self.donations.filter(status="Received").aggregate(total=Sum("amount"))["total"] or Decimal(0)

    def committed(self) -> Decimal:
        return self.sanctions.exclude(status="Cancelled").aggregate(total=Sum("amount"))["total"] or Decimal(0)

    def available(self) -> Decimal:
        return self.received() - self.committed()


@permanent
class Donation(models.Model):
    MODES = [(m, m) for m in ("Bank Transfer", "Cheque", "UPI", "Cash", "Other")]

    donor = models.ForeignKey(Donor, related_name="donations", on_delete=models.PROTECT)
    fund = models.ForeignKey(Fund, related_name="donations", on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    received_on = models.DateField()
    mode = models.CharField(max_length=20, choices=MODES)
    reference = models.CharField("Reference number", max_length=80, blank=True)
    status = models.CharField(max_length=10, choices=[("Received", "Received"), ("Reversed", "Reversed")], default="Received", editable=False)
    remarks = models.TextField(blank=True)

    class Meta:
        ordering = ["-received_on", "-pk"]

    def __str__(self):
        return f"SSF-RCT-{self.pk:05d}" if self.pk else "New donation"

    def clean(self):
        if self.amount is not None and self.amount <= 0:
            raise ValidationError({"amount": "Amount must be more than zero."})
        if self.received_on and self.received_on > timezone.localdate():
            raise ValidationError({"received_on": "Received date cannot be in the future."})
        if self.donor_id and self.fund_id and self.donor.is_foreign != self.fund.is_fcra:
            raise ValidationError("Foreign money must go to an FCRA fund, and Indian money to a non-FCRA fund.")

    def reverse(self):
        from django.db import transaction

        with transaction.atomic():
            fund = Fund.objects.select_for_update().get(pk=self.fund_id)
            self.refresh_from_db()
            if self.status == "Reversed":
                return
            if fund.available() < self.amount:
                raise ValidationError("This money is already sanctioned to students, so it cannot be reversed.")
            self.status = "Reversed"
            self.save(update_fields=["status"])
