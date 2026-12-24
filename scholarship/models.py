from django.conf import settings
from django.db import models
from django.utils import timezone

from core.files import private_path, private_storage
from core.identity import ID_TYPES
from core.models import permanent

DOCUMENT_TYPES = [(name, name) for name in (
    "Photo", "Applicant ID Proof", "10th Marksheet", "12th Marksheet", "Previous Year Marksheet", "Bonafide Certificate",
    "College Fee Structure", "Fee Payment Receipt", "Father ID Proof", "Mother ID Proof", "Guardian ID Proof",
    "Income Certificate", "Special Consideration Certificate", "Other",
)]
PARENT_STATUS = [("Living", "Living"), ("Deceased", "Deceased"), ("Not in contact", "Not in contact")]
GENDERS = [(g, g) for g in ("Female", "Male", "Other", "Prefer not to say")]
YEARS = [(y, y) for y in ("1st Year", "2nd Year", "3rd Year", "4th Year", "5th Year")]
INCOME_SOURCES = [(s, s) for s in ("Salaried", "Daily wage", "Farming", "Self-employed or business", "Pension", "No regular income", "Other")]


def money(label, **extra):
    return models.DecimalField(label, max_digits=12, decimal_places=2, null=True, blank=True, **extra)


def percent(label):
    return models.DecimalField(label, max_digits=5, decimal_places=2, null=True, blank=True)


class Scheme(models.Model):
    name = models.CharField("Scheme name", max_length=140, unique=True)
    academic_year = models.CharField(max_length=9)
    description = models.TextField(blank=True)
    is_open = models.BooleanField("Accepting applications", default=False)
    opens_on = models.DateField(null=True, blank=True)
    closes_on = models.DateField(null=True, blank=True)
    min_percentage = percent("Minimum 12th percentage")
    max_family_income = money("Maximum family income (per year)")

    class Meta:
        ordering = ["-academic_year", "name"]

    def __str__(self):
        return self.name

    def is_accepting(self, on=None) -> bool:
        on = on or timezone.localdate()
        return self.is_open and not (self.opens_on and self.opens_on > on) and not (self.closes_on and self.closes_on < on)


class SchemeDocument(models.Model):
    scheme = models.ForeignKey(Scheme, related_name="documents", on_delete=models.CASCADE)
    document_type = models.CharField("Document", max_length=40, choices=DOCUMENT_TYPES)
    mandatory = models.BooleanField(default=True)
    help_text = models.CharField(max_length=140, blank=True)

    class Meta:
        unique_together = [("scheme", "document_type")]

    def __str__(self):
        return self.document_type


@permanent
class Application(models.Model):
    class Status(models.TextChoices):
        DRAFT = "Draft"
        SUBMITTED = "Submitted"
        VERIFYING = "Under Verification"
        ACTION = "Action Required"
        VERIFIED = "Verified"
        INTERVIEW = "Interview"
        VISIT = "Home Visit"
        SELECTED = "Selected"
        SANCTIONED = "Sanctioned"
        REJECTED = "Rejected"
        WITHDRAWN = "Withdrawn"

    number = models.CharField("Application number", max_length=20, unique=True, null=True, editable=False)
    scheme = models.ForeignKey(Scheme, on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="applications", on_delete=models.PROTECT)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, related_name="+", on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    submitted_on = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField("Points to check", blank=True)
    decision_note = models.TextField(blank=True)
    consent_given = models.BooleanField(default=False)
    guardian_consent_given = models.BooleanField(default=False)

    full_name = models.CharField(max_length=140, blank=True)
    email = models.EmailField(blank=True)
    mobile = models.CharField("Mobile number", max_length=15, blank=True, db_index=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, choices=GENDERS, blank=True)
    applicant_id_type = models.CharField("Government ID type", max_length=20, choices=ID_TYPES, blank=True)
    applicant_id_enc = models.TextField(blank=True, editable=False)
    applicant_id_last4 = models.CharField(max_length=4, blank=True, editable=False)
    applicant_id_hash = models.CharField(max_length=64, blank=True, editable=False, db_index=True)
    current_address = models.TextField(blank=True)
    permanent_address = models.TextField(blank=True)
    district = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80, blank=True)
    pincode = models.CharField("PIN code", max_length=6, blank=True)

    college_name = models.CharField(max_length=180, blank=True)
    college_email = models.EmailField(blank=True)
    college_address = models.TextField(blank=True)
    department = models.CharField(max_length=120, blank=True)
    course_name = models.CharField("Course", max_length=120, blank=True)
    year_of_study = models.CharField(max_length=10, choices=YEARS, blank=True)
    course_duration_years = models.PositiveSmallIntegerField("Course duration (years)", null=True, blank=True)
    tenth_percentage = percent("10th percentage")
    twelfth_percentage = percent("12th or diploma percentage")
    annual_college_fee = money("Annual college fee (₹)")
    fee_paid = models.BooleanField("I have already paid the fee", default=False)

    father_status = models.CharField("Father", max_length=20, choices=PARENT_STATUS, blank=True)
    father_name = models.CharField("Father's full name", max_length=140, blank=True)
    father_mobile = models.CharField("Father's mobile number", max_length=15, blank=True)
    father_occupation = models.CharField("Father's occupation", max_length=120, blank=True)
    father_annual_income = money("Father's annual income (₹)")
    father_id_type = models.CharField("Father's ID type", max_length=20, choices=ID_TYPES, blank=True)
    father_id_enc = models.TextField(blank=True, editable=False)
    father_id_last4 = models.CharField(max_length=4, blank=True, editable=False)
    father_id_hash = models.CharField(max_length=64, blank=True, editable=False)

    mother_status = models.CharField("Mother", max_length=20, choices=PARENT_STATUS, blank=True)
    mother_name = models.CharField("Mother's full name", max_length=140, blank=True)
    mother_mobile = models.CharField("Mother's mobile number", max_length=15, blank=True)
    mother_occupation = models.CharField("Mother's occupation", max_length=120, blank=True)
    mother_annual_income = money("Mother's annual income (₹)")
    mother_id_type = models.CharField("Mother's ID type", max_length=20, choices=ID_TYPES, blank=True)
    mother_id_enc = models.TextField(blank=True, editable=False)
    mother_id_last4 = models.CharField(max_length=4, blank=True, editable=False)
    mother_id_hash = models.CharField(max_length=64, blank=True, editable=False)

    guardian_name = models.CharField("Guardian's name", max_length=140, blank=True)
    guardian_relation = models.CharField("Relation to you", max_length=60, blank=True)
    guardian_mobile = models.CharField("Guardian's mobile number", max_length=15, blank=True)
    guardian_id_type = models.CharField("Guardian's ID type", max_length=20, choices=ID_TYPES, blank=True)
    guardian_id_enc = models.TextField(blank=True, editable=False)
    guardian_id_last4 = models.CharField(max_length=4, blank=True, editable=False)
    guardian_id_hash = models.CharField(max_length=64, blank=True, editable=False)

    source_of_income = models.CharField("Main source of family income", max_length=40, choices=INCOME_SOURCES, blank=True)
    income_details = models.CharField("Details about the income", max_length=200, blank=True)
    annual_family_income = money("Total family income per year (₹)")
    family_members = models.PositiveSmallIntegerField(null=True, blank=True)
    is_orphan = models.BooleanField("I am an orphan", default=False)
    is_single_parent = models.BooleanField("Single parent family", default=False)
    is_differently_abled = models.BooleanField("I am differently abled", default=False)
    has_parent_disability = models.BooleanField("A parent has a disability", default=False)
    lost_earner_to_illness = models.BooleanField("We lost an earning member to illness", default=False)
    reason = models.TextField("Why do you need this scholarship?", blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(
            fields=["user", "scheme"], condition=~models.Q(status="Withdrawn"), name="one_live_application_per_scheme",
        )]

    def __str__(self):
        return f"{self.number or 'Draft'} · {self.full_name}"

    def current_documents(self):
        return [d for d in self.documents.all() if d.status != ApplicationDocument.Status.SUPERSEDED]


@permanent
class ApplicationDocument(models.Model):
    class Status(models.TextChoices):
        PENDING = "Pending"
        VERIFIED = "Verified"
        REJECTED = "Rejected"
        SUPERSEDED = "Superseded"

    application = models.ForeignKey(Application, related_name="documents", on_delete=models.PROTECT)
    document_type = models.CharField("Document", max_length=40, choices=DOCUMENT_TYPES)
    file = models.FileField(upload_to=private_path, storage=private_storage)
    original_name = models.CharField(max_length=200)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    remarks = models.CharField(max_length=300, blank=True)
    uploaded_on = models.DateTimeField(auto_now_add=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, related_name="+", on_delete=models.PROTECT)
    verified_on = models.DateTimeField(null=True)

    class Meta:
        ordering = ["document_type", "-uploaded_on"]


@permanent
class StatusLog(models.Model):
    application = models.ForeignKey(Application, related_name="history", on_delete=models.PROTECT)
    from_status = models.CharField(max_length=20)
    to_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", on_delete=models.PROTECT)
    changed_on = models.DateTimeField(auto_now_add=True)
    note = models.TextField(blank=True)

    class Meta:
        ordering = ["changed_on", "pk"]


@permanent
class Revision(models.Model):
    application = models.ForeignKey(Application, related_name="revisions", on_delete=models.PROTECT)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", on_delete=models.PROTECT)
    changed_on = models.DateTimeField(auto_now_add=True)
    previous = models.JSONField()

    class Meta:
        ordering = ["-changed_on"]


@permanent
class Assessment(models.Model):
    TYPES = [(t, t) for t in ("Interview", "Home Visit", "Phone Check", "College Check")]
    STATUSES = [(s, s) for s in ("Scheduled", "Completed", "Cancelled")]
    RECOMMENDATIONS = [(r, r) for r in ("Recommend", "Recommend with reservation", "Do not recommend")]

    application = models.ForeignKey(Application, related_name="assessments", on_delete=models.PROTECT)
    assessment_type = models.CharField("Type", max_length=20, choices=TYPES)
    scheduled_on = models.DateTimeField()
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=STATUSES, default="Scheduled")
    recommendation = models.CharField(max_length=30, choices=RECOMMENDATIONS, blank=True)
    score = models.PositiveSmallIntegerField("Score (out of 10)", null=True, blank=True)
    notes = models.TextField(blank=True)
    attachment = models.FileField(upload_to=private_path, storage=private_storage, blank=True)

    class Meta:
        ordering = ["scheduled_on"]


@permanent
class Sanction(models.Model):
    STATUSES = [(s, s) for s in ("Active", "Completed", "Cancelled")]

    number = models.CharField(max_length=20, unique=True, null=True, editable=False)
    application = models.ForeignKey(Application, related_name="sanctions", on_delete=models.PROTECT)
    fund = models.ForeignKey("donors.Fund", related_name="sanctions", on_delete=models.PROTECT)
    amount = models.DecimalField("Sanctioned amount", max_digits=12, decimal_places=2)
    status = models.CharField(max_length=12, choices=STATUSES, default="Active")
    remarks = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(
            fields=["application"], condition=~models.Q(status="Cancelled"), name="one_live_sanction_per_application",
        )]

    def __str__(self):
        return self.number or "Sanction"


@permanent
class Instalment(models.Model):
    class Status(models.TextChoices):
        PLANNED = "Planned"
        APPROVED = "Approved"
        PAID = "Paid"
        CONFIRMED = "Receipt Confirmed"
        REVERSED = "Reversed"

    sanction = models.ForeignKey(Sanction, related_name="instalments", on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    due_date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, related_name="+", on_delete=models.PROTECT)
    approved_on = models.DateTimeField(null=True)
    payment_reference = models.CharField(max_length=80, blank=True)
    paid_on = models.DateField(null=True)
    receipt = models.FileField(upload_to=private_path, storage=private_storage, blank=True)
    remarks = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["due_date", "pk"]
