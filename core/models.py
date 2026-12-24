from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models.signals import pre_delete
from django.utils import timezone


class PermanentRecordError(Exception):
    pass


def block_delete(sender, instance, **kwargs):
    raise PermanentRecordError(f"{sender._meta.verbose_name.title()} records are kept permanently and cannot be deleted.")


def permanent(model):
    pre_delete.connect(block_delete, sender=model, weak=False, dispatch_uid=f"permanent-{model._meta.label}")
    return model


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, is_active=True)
        return self.create_user(email, password, **extra)

    def get_by_natural_key(self, email):
        return self.get(email__iexact=email)


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=140)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField("Staff sign-in", default=False)
    failed_logins = models.PositiveSmallIntegerField(default=0, editable=False)
    locked_until = models.DateTimeField(null=True, blank=True, editable=False)
    date_joined = models.DateTimeField(default=timezone.now, editable=False)

    objects = UserManager()
    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    def save(self, *args, **kwargs):
        self.email = self.email.lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.full_name or self.email

    def get_short_name(self):
        return (self.full_name or self.email).split()[0]


class SevaSettings(models.Model):
    academic_year = models.CharField("Current academic year", max_length=9)
    support_email = models.EmailField()
    consent_version = models.CharField(max_length=12)
    consent_text = models.TextField()
    guardian_consent_text = models.TextField()
    max_upload_mb = models.PositiveSmallIntegerField("Maximum upload size (MB)", default=5)

    class Meta:
        verbose_name = verbose_name_plural = "Settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def __str__(self):
        return "Seva settings"

    @classmethod
    def load(cls):
        start = timezone.localdate()
        year = start.year if start.month >= 6 else start.year - 1
        obj, _ = cls.objects.get_or_create(pk=1, defaults={
            "academic_year": f"{year}-{str(year + 1)[2:]}",
            "support_email": "educational.support@sevasahayog.org",
            "consent_version": "1.0",
            "consent_text": (
                "I confirm that the information and documents I have given are true. I agree that Seva Sahayog Foundation "
                "may collect, verify and keep them to decide on and manage my scholarship, and may contact my college and family for this."
            ),
            "guardian_consent_text": "I am the parent or guardian of this applicant and I agree to the above on their behalf.",
        })
        return obj


class PartnerOrganisation(models.Model):
    class Type(models.TextChoices):
        MNC = "MNC"
        STARTUP = "Startup"
        COLLEGE = "College"
        NGO = "NGO"
        GOVERNMENT = "Government"
        TRUST = "Trust"
        OTHER = "Other"

    name = models.CharField(max_length=140, unique=True)
    organisation_type = models.CharField("Type", max_length=20, choices=Type.choices)
    city = models.CharField(max_length=80, blank=True)
    website = models.URLField(blank=True)
    contact_person = models.CharField(max_length=140, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


@permanent
class ConsentRecord(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    purpose = models.CharField(max_length=80)
    reference = models.CharField(max_length=40)
    consent_version = models.CharField(max_length=12)
    consent_text = models.TextField()
    guardian_name = models.CharField(max_length=140, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    given_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.reference} consent"


@permanent
class AccessLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Accessed by", on_delete=models.PROTECT)
    record = models.CharField(max_length=60)
    field = models.CharField(max_length=40)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    accessed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Sensitive data access"
        verbose_name_plural = "Sensitive data access log"
        ordering = ["-accessed_at"]

    def __str__(self):
        return f"{self.user} viewed {self.field} of {self.record}"
