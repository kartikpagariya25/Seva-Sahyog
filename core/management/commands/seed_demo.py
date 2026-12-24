from datetime import timedelta

from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core import roles
from core.models import PartnerOrganisation, SevaSettings, User
from core.permissions import sync_roles
from donors.models import Donation, Donor, Fund
from education.models import Batch, Centre, Enrolment, Learner
from scholarship.models import Scheme

DOMAIN = "seva.test"
USERS = (
    ("master", "Meera Master", roles.MASTER_ADMIN),
    ("scholarship.admin", "Sanjay Scholarship", roles.SCHOLARSHIP_ADMIN),
    ("staff", "Sneha Staff", roles.SCHOLARSHIP_STAFF),
    ("finance", "Farhan Finance", roles.FINANCE_ADMIN),
    ("donors", "Deepa Donor", roles.DONOR_ADMIN),
    ("education", "Esha Education", roles.EDUCATION_ADMIN),
    ("volunteers", "Vinay Volunteer", roles.VOLUNTEER_ADMIN),
    ("hr", "Harsha HR", roles.HR_ADMIN),
    ("teacher", "Tanvi Teacher", roles.TEACHER),
    ("student", "Asha Student", roles.APPLICANT),
)
DOCUMENTS = (
    "Photo", "Applicant ID Proof", "12th Marksheet", "Bonafide Certificate", "College Fee Structure", "Income Certificate",
)


class Command(BaseCommand):
    help = "Create demo users and records. Never run this on the live server."

    def add_arguments(self, parser):
        parser.add_argument("password")

    def handle(self, *args, password, **options):
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None
        sync_roles()
        year = SevaSettings.load().academic_year
        today = timezone.localdate()
        users = {}
        for handle, full_name, role in USERS:
            email = f"{handle}@{DOMAIN}"
            user = User.objects.filter(email=email).first()
            if not user:
                user = User.objects.create_user(email, password, full_name=full_name)
                user.groups.add(Group.objects.get(name=role))
                if role == roles.MASTER_ADMIN:
                    user.is_superuser = user.is_staff = True
                    user.save()
            users[handle] = user

        scheme, created = Scheme.objects.get_or_create(name=f"Shikshan Sahayya Yojana {year}", defaults={
            "academic_year": year, "is_open": True, "closes_on": today + timedelta(days=120),
            "min_percentage": 65, "max_family_income": 500000,
            "description": "Educational assistance for first year Commerce, Engineering, BCA and BSc IT students.",
        })
        if created:
            for name in DOCUMENTS:
                scheme.documents.create(document_type=name)

        partner, _ = PartnerOrganisation.objects.get_or_create(name="Demo Technologies Pvt Ltd", defaults={"organisation_type": "MNC", "city": "Pune"})
        donor, _ = Donor.objects.get_or_create(name="Demo CSR Partner", defaults={"donor_type": "CSR", "organisation": partner})
        fund, created = Fund.objects.get_or_create(name="Demo Education Fund", defaults={"donor": donor})
        if created:
            Donation.objects.create(donor=donor, fund=fund, amount=500000, received_on=today, mode="Bank Transfer")

        centre, _ = Centre.objects.get_or_create(name="Demo Abhyasika", defaults={"centre_type": "Abhyasika (Study Centre)", "city": "Pune"})
        batch, created = Batch.objects.get_or_create(name="Std 8 Evening", centre=centre, defaults={
            "batch_type": "School Classes", "standard": 8, "teacher": users["teacher"], "academic_year": year, "status": "Running",
        })
        if created:
            for name in ("Rahul Demo", "Priya Demo", "Imran Demo"):
                learner = Learner.objects.create(
                    full_name=name, date_of_birth=today.replace(year=today.year - 13), centre=centre,
                    guardian_name="Demo Guardian", guardian_consent=True, consent_date=today,
                )
                Enrolment.objects.create(learner=learner, batch=batch)
        self.stdout.write(self.style.SUCCESS(f"Demo data ready. Sign in as master@{DOMAIN} with your password."))
