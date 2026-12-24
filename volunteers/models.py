from django.conf import settings
from django.db import models

from core.models import PartnerOrganisation


class Volunteer(models.Model):
    full_name = models.CharField(max_length=140)
    email = models.EmailField(unique=True)
    mobile = models.CharField(max_length=15, blank=True)
    city = models.CharField(max_length=80, blank=True)
    organisation = models.ForeignKey(PartnerOrganisation, null=True, blank=True, verbose_name="Company or college", on_delete=models.PROTECT)
    portal_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=10, choices=[(s, s) for s in ("Applied", "Active", "Inactive")], default="Applied")
    skills = models.TextField(blank=True)
    availability = models.CharField(max_length=140, blank=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class Activity(models.Model):
    title = models.CharField(max_length=180)
    date = models.DateField()
    centre = models.ForeignKey("education.Centre", null=True, blank=True, on_delete=models.PROTECT)
    organisation = models.ForeignKey(PartnerOrganisation, null=True, blank=True, verbose_name="Partner", on_delete=models.PROTECT)
    status = models.CharField(max_length=10, choices=[(s, s) for s in ("Planned", "Completed", "Cancelled")], default="Planned")
    summary = models.TextField(blank=True)

    class Meta:
        ordering = ["-date"]
        verbose_name = "Volunteer activity"
        verbose_name_plural = "Volunteer activities"

    def __str__(self):
        return self.title

    def total_hours(self):
        return sum(p.hours for p in self.participants.all() if p.attended)


class Participation(models.Model):
    activity = models.ForeignKey(Activity, related_name="participants", on_delete=models.CASCADE)
    volunteer = models.ForeignKey(Volunteer, on_delete=models.PROTECT)
    hours = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    attended = models.BooleanField(default=False)

    class Meta:
        unique_together = [("activity", "volunteer")]
