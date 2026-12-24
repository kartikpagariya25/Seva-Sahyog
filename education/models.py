from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from core.models import PartnerOrganisation

GENDERS = [(g, g) for g in ("Female", "Male", "Other")]


def age_on(born, today=None) -> int:
    today = today or timezone.localdate()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


class Centre(models.Model):
    TYPES = [(t, t) for t in ("Abhyasika (Study Centre)", "Skill Training Centre", "School")]

    name = models.CharField("Centre name", max_length=140, unique=True)
    centre_type = models.CharField("Type", max_length=40, choices=TYPES)
    city = models.CharField(max_length=80)
    locality = models.CharField("Vasti or village", max_length=120, blank=True)
    coordinator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    active = models.BooleanField(default=True)
    address = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Batch(models.Model):
    TYPES = [("School Classes", "School Classes"), ("Vocational Training", "Vocational Training")]

    name = models.CharField("Batch name", max_length=140)
    centre = models.ForeignKey(Centre, on_delete=models.PROTECT)
    batch_type = models.CharField("Type", max_length=30, choices=TYPES)
    standard = models.PositiveSmallIntegerField(null=True, blank=True, choices=[(n, f"Std {n}") for n in range(1, 11)])
    trade = models.CharField(max_length=20, blank=True, choices=[(t, t) for t in ("Electrician", "Fitter", "Tester", "Wireman", "Other")])
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, verbose_name="Teacher or trainer", on_delete=models.SET_NULL)
    academic_year = models.CharField(max_length=9)
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    timing = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=12, choices=[(s, s) for s in ("Planned", "Running", "Completed")], default="Planned")

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Class batches"

    def __str__(self):
        return f"{self.name} ({self.centre})"


class Learner(models.Model):
    full_name = models.CharField(max_length=140)
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=10, choices=GENDERS, blank=True)
    school_name = models.CharField("School", max_length=180, blank=True)
    centre = models.ForeignKey(Centre, on_delete=models.PROTECT)
    guardian_name = models.CharField(max_length=140)
    guardian_mobile = models.CharField(max_length=15, blank=True)
    guardian_consent = models.BooleanField("Guardian consent received", default=False)
    consent_date = models.DateField(null=True, blank=True)
    address = models.TextField(blank=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name

    def clean(self):
        if not self.date_of_birth:
            return
        if self.date_of_birth >= timezone.localdate():
            raise ValidationError({"date_of_birth": "Date of birth must be in the past."})
        if age_on(self.date_of_birth) < 18 and not self.guardian_consent:
            raise ValidationError({"guardian_consent": "Record the guardian's consent before adding a learner under 18."})
        if self.guardian_consent and not self.consent_date:
            self.consent_date = timezone.localdate()


class Enrolment(models.Model):
    learner = models.ForeignKey(Learner, related_name="enrolments", on_delete=models.PROTECT)
    batch = models.ForeignKey(Batch, related_name="enrolments", on_delete=models.PROTECT)
    enrolled_on = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=12, choices=[(s, s) for s in ("Active", "Completed", "Dropped")], default="Active")
    remarks = models.TextField(blank=True)

    class Meta:
        unique_together = [("learner", "batch")]

    def __str__(self):
        return f"{self.learner} in {self.batch.name}"


class Attendance(models.Model):
    batch = models.ForeignKey(Batch, on_delete=models.PROTECT)
    date = models.DateField()
    topic = models.CharField("Topic taught", max_length=200, blank=True)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, editable=False, related_name="+", on_delete=models.PROTECT)

    class Meta:
        unique_together = [("batch", "date")]
        ordering = ["-date"]
        verbose_name_plural = "Attendance"

    def __str__(self):
        return f"{self.batch.name} on {self.date:%d-%m-%Y}"


class AttendanceEntry(models.Model):
    attendance = models.ForeignKey(Attendance, related_name="entries", on_delete=models.CASCADE)
    learner = models.ForeignKey(Learner, on_delete=models.PROTECT)
    present = models.BooleanField(default=False)

    class Meta:
        unique_together = [("attendance", "learner")]


class Placement(models.Model):
    learner = models.ForeignKey(Learner, on_delete=models.PROTECT)
    employer = models.ForeignKey(PartnerOrganisation, on_delete=models.PROTECT)
    job_title = models.CharField(max_length=140)
    joined_on = models.DateField(null=True, blank=True)
    monthly_salary = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=10, choices=[(s, s) for s in ("Offered", "Joined", "Left")], default="Offered")

    class Meta:
        verbose_name = "Job placement"

    def __str__(self):
        return f"{self.learner} at {self.employer}"
