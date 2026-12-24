from datetime import date

from django import forms

from scholarship.models import Application
from scholarship.services import ID_PREFIXES, STUDENT_FIELDS

SECTIONS = (
    ("you", "About you", ("full_name", "email", "mobile", "date_of_birth", "gender", "applicant_id_type", "applicant_id_number")),
    ("address", "Address", ("current_address", "permanent_address", "district", "state", "pincode")),
    ("college", "College and course", (
        "college_name", "college_email", "college_address", "department", "course_name", "year_of_study",
        "course_duration_years", "tenth_percentage", "twelfth_percentage", "annual_college_fee", "fee_paid",
    )),
    ("father", "Father", ("father_status", "father_name", "father_mobile", "father_occupation", "father_annual_income", "father_id_type", "father_id_number")),
    ("mother", "Mother", ("mother_status", "mother_name", "mother_mobile", "mother_occupation", "mother_annual_income", "mother_id_type", "mother_id_number")),
    ("guardian", "Guardian", ("guardian_name", "guardian_relation", "guardian_mobile", "guardian_id_type", "guardian_id_number")),
    ("income", "Family income", ("source_of_income", "income_details", "annual_family_income", "family_members")),
    ("circumstances", "Special circumstances", ("is_orphan", "is_single_parent", "is_differently_abled", "has_parent_disability", "lost_earner_to_illness")),
    ("reason", "Why you need it", ("reason",)),
)
NOTES = {
    "you": "Use your name exactly as it appears on your ID.",
    "guardian": "Fill this only if you are under 18 or neither parent is living.",
    "circumstances": "Tick what applies. A certificate is needed for anything you tick.",
}
WIDE = {"current_address", "permanent_address", "college_address", "reason", "income_details"}


class ApplicationForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = STUDENT_FIELDS
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "current_address": forms.Textarea(attrs={"rows": 3}),
            "permanent_address": forms.Textarea(attrs={"rows": 3}),
            "college_address": forms.Textarea(attrs={"rows": 3}),
            "reason": forms.Textarea(attrs={"rows": 6}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = False
        for prefix in ID_PREFIXES:
            saved = getattr(self.instance, f"{prefix}_id_last4")
            hint = f"Saved, ending {saved}. Leave blank to keep it." if saved else "Stored encrypted."
            self.fields[f"{prefix}_id_number"] = forms.CharField(
                label="Government ID number", required=False, help_text=hint, widget=forms.TextInput(attrs={"autocomplete": "off"}),
            )

    def _post_clean(self):
        pass

    def numbers(self) -> dict:
        return {prefix: self.cleaned_data.get(f"{prefix}_id_number") for prefix in ID_PREFIXES}

    def sections(self):
        for key, title, names in SECTIONS:
            yield {"key": key, "title": title, "note": NOTES.get(key, ""), "fields": [(self[name], name in WIDE) for name in names]}


def details(app):
    for _, title, names in SECTIONS:
        rows = []
        for name in names:
            if name.endswith("_id_number"):
                prefix = name.removesuffix("_id_number")
                last4 = getattr(app, f"{prefix}_id_last4")
                if last4:
                    rows.append(("Government ID number", f"•••• {last4}", prefix))
                continue
            field = Application._meta.get_field(name)
            value = getattr(app, name)
            if field.get_internal_type() == "BooleanField":
                value = "Yes" if value else "No"
            elif isinstance(value, date):
                value = value.strftime("%d %b %Y")
            rows.append((str(field.verbose_name).capitalize(), value if value not in (None, "") else "—", None))
        yield title, rows
