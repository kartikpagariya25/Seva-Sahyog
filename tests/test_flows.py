import re
import tempfile
from datetime import date, timedelta
from io import StringIO
from unittest import mock

from django.conf import settings
from django.contrib import admin
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.files import private_storage
from core.models import AccessLog, PermanentRecordError, User
from donors.models import Fund
from education.models import Attendance, Batch
from scholarship.models import Application, Sanction, Scheme
from support.models import Ticket

PASSWORD = "Trial-run-pass-42"
TEST_CACHE = {"default": {
    "BACKEND": "django.core.cache.backends.redis.RedisCache",
    "LOCATION": settings.CACHES["default"]["LOCATION"].rsplit("/", 1)[0] + "/15",
}}


def pdf(name="file.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4 test", content_type="application/pdf")


@override_settings(CACHES=TEST_CACHE, TWO_FACTOR=False)
class PortalTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", PASSWORD, stdout=StringIO())

    def setUp(self):
        cache.clear()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.dict(private_storage.__dict__, {"base_location": folder.name, "location": folder.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def user(self, handle):
        return User.objects.get(email=f"{handle}@seva.test")

    def as_user(self, handle):
        self.client.force_login(self.user(handle))

    def post(self, url, data=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(url, data or {})

    def form_data(self):
        return {
            "full_name": "Asha Student", "email": "student@seva.test", "mobile": "9876543210", "date_of_birth": "2005-04-02",
            "gender": "Female", "applicant_id_type": "PAN", "applicant_id_number": "ABCDE1234F",
            "current_address": "12 Station Road", "district": "Pune", "state": "Maharashtra", "pincode": "411030",
            "college_name": "City College", "college_email": "office@college.test", "college_address": "College Road",
            "department": "Computer", "course_name": "BCA", "year_of_study": "1st Year", "course_duration_years": "3",
            "twelfth_percentage": "81", "annual_college_fee": "42000", "father_status": "Living", "father_name": "Ramesh",
            "father_mobile": "9876543211", "father_occupation": "Driver", "father_id_type": "PAN",
            "father_id_number": "ABCDE1234G", "mother_status": "Living", "mother_name": "Sita",
            "mother_mobile": "9876543212", "mother_occupation": "Tailor", "mother_id_type": "PAN",
            "mother_id_number": "ABCDE1234H", "source_of_income": "Daily wage", "annual_family_income": "180000",
            "reason": "I want to finish my degree.",
        }

    def submit_application(self) -> Application:
        self.as_user("student")
        scheme = Scheme.objects.get()
        response = self.post(reverse("apply-start", args=[scheme.pk]))
        app = Application.objects.get()
        self.assertRedirects(response, reverse("apply-detail", args=[app.pk]))
        slots = self.client.get(response.url).context["slots"]
        data = self.form_data() | {slot["input"]: pdf() for slot in slots if slot["required"]}
        data |= {slot["input"]: pdf() for slot in slots if slot["name"] in ("Father ID Proof", "Mother ID Proof")}
        self.post(response.url, data | {"action": "submit", "consent": "on"})
        app.refresh_from_db()
        self.assertEqual(app.status, "Submitted")
        return app

    def staff_step(self, app, handle, **data):
        self.as_user(handle)
        response = self.post(reverse("staff-application", args=[app.pk]), data)
        app.refresh_from_db()
        return response

    def verify(self, app):
        self.staff_step(app, "staff", action="start")
        for document in app.current_documents():
            self.staff_step(app, "staff", action="document", document=document.pk, status="Verified")
        app = Application.objects.get(pk=app.pk)
        self.staff_step(app, "staff", action="verified")
        self.assertEqual(app.status, "Verified")
        return app

    def test_signup_sets_password_and_signs_in(self):
        self.post(reverse("signup"), {"full_name": "New Student", "email": "new@seva.test"})
        account = User.objects.get(email="new@seva.test")
        self.assertFalse(account.is_active)
        link = re.search(r"(/accounts/password/\S+)", mail.outbox[0].body).group(1)
        self.assertEqual(self.client.get(link).status_code, 200)
        self.post(link, {"new_password1": PASSWORD, "new_password2": PASSWORD})
        response = self.client.post(reverse("login"), {"email": "new@seva.test", "password": PASSWORD})
        self.assertRedirects(response, reverse("after-login"), target_status_code=302)
        self.assertEqual(self.client.get(link).status_code, 400)

    def test_account_locks_after_five_wrong_passwords(self):
        for _ in range(5):
            self.client.post(reverse("login"), {"email": "student@seva.test", "password": "wrong-password"})
        response = self.client.post(reverse("login"), {"email": "student@seva.test", "password": PASSWORD})
        self.assertContains(response, "Too many wrong attempts")

    @override_settings(TWO_FACTOR=True)
    def test_staff_need_the_emailed_code(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("login"), {"email": "finance@seva.test", "password": PASSWORD})
        self.assertRedirects(response, reverse("verify-code"))
        self.assertNotIn("_auth_user_id", self.client.session)
        code = re.search(r"code is (\d{6})", mail.outbox[0].body).group(1)
        wrong = "000000" if code != "000000" else "111111"
        self.assertContains(self.client.post(reverse("verify-code"), {"code": wrong}), "not correct")
        response = self.client.post(reverse("verify-code"), {"code": code})
        self.assertRedirects(response, reverse("after-login"), target_status_code=302)

    def test_application_to_completed_disbursal(self):
        app = self.submit_application()
        self.assertEqual(app.applicant_id_last4, "234F")
        self.assertNotIn("ABCDE1234F", app.applicant_id_enc)
        app = self.verify(app)

        self.staff_step(app, "scholarship.admin", action="decide", decision="Selected", note="Well done")
        self.assertEqual(app.status, "Selected")
        self.assertIn("selected", mail.outbox[-1].subject.lower())

        today = timezone.localdate()
        self.staff_step(
            app, "scholarship.admin", action="sanction", fund=Fund.objects.get().pk, amount="40000",
            amount_1="20000", due_1=today.isoformat(), amount_2="20000", due_2=(today + timedelta(days=90)).isoformat(),
        )
        self.assertEqual(app.status, "Sanctioned")
        sanction = Sanction.objects.get()
        url = reverse("staff-sanction", args=[sanction.pk])

        for row in sanction.instalments.all():
            self.as_user("finance")
            self.post(url, {"action": "approve", "instalment": row.pk})
            self.post(url, {"action": "paid", "instalment": row.pk, "reference": "NEFT-1"})
            self.as_user("student")
            self.post(reverse("apply-receipt", args=[row.pk]), {"receipt": pdf()})
            self.as_user("finance")
            self.post(url, {"action": "confirm", "instalment": row.pk})

        sanction.refresh_from_db()
        self.assertEqual(sanction.status, "Completed")
        self.as_user("student")
        self.assertContains(self.client.get(reverse("apply-home")), "Receipt Confirmed")

    def test_creator_cannot_approve_their_own_sanction(self):
        app = self.verify(self.submit_application())
        self.staff_step(app, "master", action="decide", decision="Selected")
        today = timezone.localdate().isoformat()
        self.staff_step(app, "master", action="sanction", fund=Fund.objects.get().pk, amount="1000", amount_1="1000", due_1=today)
        sanction = Sanction.objects.get()
        row = sanction.instalments.get()
        response = self.post(reverse("staff-sanction", args=[sanction.pk]), {"action": "approve", "instalment": row.pk})
        self.assertEqual(response.status_code, 403)
        row.refresh_from_db()
        self.assertEqual(row.status, "Planned")

    def test_query_ticket_and_resubmission_keep_old_values(self):
        app = self.submit_application()
        self.staff_step(app, "staff", action="start")
        self.staff_step(app, "staff", action="query", subject="Income certificate", message="Please correct the income.")
        self.assertEqual(app.status, "Action Required")
        self.as_user("student")
        self.post(reverse("apply-detail", args=[app.pk]), self.form_data() | {"annual_family_income": "200000", "action": "resubmit"})
        app.refresh_from_db()
        self.assertEqual(app.status, "Under Verification")
        self.assertEqual(app.revisions.get().previous["annual_family_income"], "180000.00")
        ticket = Ticket.objects.get()
        self.assertEqual(ticket.status, "Awaiting Staff")
        self.assertContains(self.client.get(reverse("support-ticket", args=[ticket.pk])), "Please correct the income.")
        self.as_user("staff")
        self.assertContains(self.client.get(reverse("staff-application", args=[app.pk])), "Changes by the applicant")

    def test_private_data_is_closed_to_others(self):
        app = self.submit_application()
        document = app.current_documents()[0]
        document_url = reverse("private-file", args=["document", document.pk])
        self.assertEqual(self.client.get(document_url).status_code, 200)

        other = User.objects.create_user("other@seva.test", PASSWORD, full_name="Other")
        other.groups.add(self.user("student").groups.get())
        self.client.force_login(other)
        self.assertEqual(self.client.get(document_url).status_code, 403)
        self.assertEqual(self.client.get(reverse("apply-detail", args=[app.pk])).status_code, 404)

        self.as_user("teacher")
        self.assertEqual(self.client.get(reverse("staff-applications")).status_code, 403)
        self.assertEqual(self.client.get(document_url).status_code, 403)

        self.client.logout()
        self.assertEqual(self.client.get(document_url).status_code, 302)

    def test_full_government_id_is_logged_when_shown(self):
        app = self.submit_application()
        response = self.staff_step(app, "staff", action="reveal", prefix="applicant")
        self.assertContains(response, "ABCDE1234F")
        self.assertEqual(AccessLog.objects.get().record, app.number)

    def test_records_cannot_be_deleted(self):
        app = self.submit_application()
        with self.assertRaises(ProtectedError):
            app.delete()
        with self.assertRaises(PermanentRecordError):
            app.history.get().delete()

    def test_teacher_marks_attendance(self):
        batch = Batch.objects.get()
        learner = batch.enrolments.first().learner
        self.as_user("teacher")
        self.post(reverse("staff-attendance"), {
            "batch": batch.pk, "date": date.today().isoformat(), "topic": "Fractions", "present": [learner.pk],
        })
        record = Attendance.objects.get()
        self.assertEqual(record.entries.filter(present=True).count(), 1)

    def test_every_page_opens_for_the_master_admin(self):
        self.client.logout()
        self.assertContains(self.client.get(reverse("home")), "Shikshan Sahayya Yojana")
        for name in ("login", "signup", "reset", "reset-sent"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.as_user("master")
        for name in ("staff-home", "staff-applications", "staff-sanctions", "staff-tickets", "staff-attendance", "admin:index"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        for model in admin.site._registry:
            base = f"admin:{model._meta.app_label}_{model._meta.model_name}"
            self.assertEqual(self.client.get(reverse(f"{base}_changelist")).status_code, 200, base)
            add = self.client.get(reverse(f"{base}_add"))
            self.assertIn(add.status_code, (200, 403), base)
