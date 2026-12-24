from django.conf import settings
from django.db import models


class StaffMember(models.Model):
    DEPARTMENTS = [(d, d) for d in ("Scholarship", "Finance", "Education", "Volunteering", "Donor Relations", "Administration")]

    employee_code = models.CharField(max_length=30, unique=True)
    full_name = models.CharField(max_length=140)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, verbose_name="Login", on_delete=models.SET_NULL)
    designation = models.CharField(max_length=100, blank=True)
    department = models.CharField(max_length=30, choices=DEPARTMENTS)
    office = models.CharField(max_length=10, choices=[(o, o) for o in ("Pune", "Mumbai", "Other")], default="Pune")
    joined_on = models.DateField(null=True, blank=True)
    mobile = models.CharField(max_length=15, blank=True)
    status = models.CharField(max_length=8, choices=[("Active", "Active"), ("Left", "Left")], default="Active")

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} ({self.employee_code})"
