from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError

from core import identity
from core.admin import KeepAdmin
from donors.models import Donation, Donor, Fund


class DonorForm(forms.ModelForm):
    pan = forms.CharField(label="PAN", required=False, help_text="Stored encrypted. Leave blank to keep the saved number.")

    class Meta:
        model = Donor
        fields = "__all__"

    def clean_pan(self):
        value = self.cleaned_data["pan"]
        return identity.clean_id("PAN", value, "Donor") if value else ""

    def save(self, commit=True):
        pan = self.cleaned_data.get("pan")
        if pan:
            self.instance.pan_enc, self.instance.pan_last4 = identity.encrypt(pan), pan[-4:]
        return super().save(commit)


@admin.register(Donor)
class DonorAdmin(KeepAdmin):
    form = DonorForm
    list_display = ("name", "donor_type", "organisation", "is_foreign")
    list_filter = ("donor_type", "is_foreign")
    search_fields = ("name", "email")
    readonly_fields = ("pan_last4",)


@admin.register(Fund)
class FundAdmin(KeepAdmin):
    list_display = ("name", "donor", "is_fcra", "received_money", "sanctioned_money", "available_money")
    search_fields = ("name",)

    @admin.display(description="Received (₹)")
    def received_money(self, fund):
        return f"{fund.received():,.2f}"

    @admin.display(description="Sanctioned (₹)")
    def sanctioned_money(self, fund):
        return f"{fund.committed():,.2f}"

    @admin.display(description="Available (₹)")
    def available_money(self, fund):
        return f"{fund.available():,.2f}"


@admin.register(Donation)
class DonationAdmin(KeepAdmin):
    list_display = ("receipt_number", "donor", "fund", "amount", "received_on", "status")
    list_filter = ("status", "fund", "mode")
    actions = ["reverse_donations"]

    @admin.display(description="Receipt", ordering="pk")
    def receipt_number(self, donation):
        return str(donation)

    def get_readonly_fields(self, request, obj=None):
        return ("donor", "fund", "amount", "received_on", "mode", "status") if obj else ()

    @admin.action(description="Reverse selected donations", permissions=["change"])
    def reverse_donations(self, request, queryset):
        for donation in queryset:
            try:
                donation.reverse()
            except ValidationError as error:
                self.message_user(request, f"{donation}: {' '.join(error.messages)}", messages.ERROR)
