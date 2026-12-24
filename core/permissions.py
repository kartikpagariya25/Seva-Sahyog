from django.apps import apps
from django.contrib.auth.models import Group, Permission

from core import roles

MATRIX = {
    "core.user": {},
    "core.sevasettings": {},
    "core.partnerorganisation": {roles.DONOR_ADMIN: "vac", roles.VOLUNTEER_ADMIN: "vac"},
    "core.consentrecord": {roles.SCHOLARSHIP_ADMIN: "v"},
    "core.accesslog": {},
    "scholarship.scheme": {roles.SCHOLARSHIP_ADMIN: "vacd", roles.SCHOLARSHIP_STAFF: "v", roles.FINANCE_ADMIN: "v", roles.DONOR_ADMIN: "v"},
    "scholarship.schemedocument": {roles.SCHOLARSHIP_ADMIN: "vacd", roles.SCHOLARSHIP_STAFF: "v"},
    "donors.donor": {roles.DONOR_ADMIN: "vac", roles.FINANCE_ADMIN: "v"},
    "donors.fund": {roles.DONOR_ADMIN: "vac", roles.FINANCE_ADMIN: "vac", roles.SCHOLARSHIP_ADMIN: "v"},
    "donors.donation": {roles.DONOR_ADMIN: "vac", roles.FINANCE_ADMIN: "vac"},
    "education.centre": {roles.EDUCATION_ADMIN: "vac", roles.VOLUNTEER_ADMIN: "v"},
    "education.batch": {roles.EDUCATION_ADMIN: "vac"},
    "education.learner": {roles.EDUCATION_ADMIN: "vac"},
    "education.enrolment": {roles.EDUCATION_ADMIN: "vacd"},
    "education.attendance": {roles.EDUCATION_ADMIN: "vac"},
    "education.attendanceentry": {roles.EDUCATION_ADMIN: "vacd"},
    "education.placement": {roles.EDUCATION_ADMIN: "vac"},
    "volunteers.volunteer": {roles.VOLUNTEER_ADMIN: "vac", roles.EDUCATION_ADMIN: "v"},
    "volunteers.activity": {roles.VOLUNTEER_ADMIN: "vac", roles.EDUCATION_ADMIN: "vac"},
    "volunteers.participation": {roles.VOLUNTEER_ADMIN: "vacd", roles.EDUCATION_ADMIN: "vacd"},
    "hr.staffmember": {roles.HR_ADMIN: "vac"},
}
CODES = {"v": "view", "a": "add", "c": "change", "d": "delete"}


def sync_roles() -> None:
    groups = {name: Group.objects.get_or_create(name=name)[0] for name in roles.ALL_ROLES}
    granted = {name: [] for name in roles.ALL_ROLES}
    for label, rules in MATRIX.items():
        model = apps.get_model(label)
        name = model._meta.model_name
        found = {p.codename: p for p in Permission.objects.filter(content_type__app_label=model._meta.app_label, content_type__model=name)}
        for role, letters in rules.items():
            granted[role] += [found[f"{CODES[letter]}_{name}"] for letter in letters]
    for name, group in groups.items():
        group.permissions.set(granted[name])
