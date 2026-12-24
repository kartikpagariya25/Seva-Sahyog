from django.core.exceptions import PermissionDenied

MASTER_ADMIN = "SSF Master Admin"
SCHOLARSHIP_ADMIN = "Scholarship Admin"
SCHOLARSHIP_STAFF = "Scholarship Staff"
FINANCE_ADMIN = "Finance Admin"
DONOR_ADMIN = "Donor Admin"
EDUCATION_ADMIN = "Education Admin"
VOLUNTEER_ADMIN = "Volunteer Admin"
HR_ADMIN = "HR Admin"
TEACHER = "Teacher"
APPLICANT = "Applicant"

STAFF_ROLES = (
    MASTER_ADMIN, SCHOLARSHIP_ADMIN, SCHOLARSHIP_STAFF, FINANCE_ADMIN, DONOR_ADMIN,
    EDUCATION_ADMIN, VOLUNTEER_ADMIN, HR_ADMIN, TEACHER,
)
ALL_ROLES = STAFF_ROLES + (APPLICANT,)
TWO_FACTOR_ROLES = tuple(role for role in STAFF_ROLES if role != TEACHER)

VERIFIERS = (SCHOLARSHIP_ADMIN, SCHOLARSHIP_STAFF)
DECIDERS = (SCHOLARSHIP_ADMIN,)
FINANCE = (FINANCE_ADMIN,)
SANCTION_VIEWERS = (SCHOLARSHIP_ADMIN, SCHOLARSHIP_STAFF, FINANCE_ADMIN, DONOR_ADMIN)
APPLICATION_VIEWERS = (SCHOLARSHIP_ADMIN, SCHOLARSHIP_STAFF, FINANCE_ADMIN)
TICKET_AGENTS = (SCHOLARSHIP_ADMIN, SCHOLARSHIP_STAFF, FINANCE_ADMIN)
TEACHING = (EDUCATION_ADMIN, TEACHER)


def role_names(user) -> set[str]:
    if not user.is_authenticated:
        return set()
    if not hasattr(user, "_role_names"):
        user._role_names = set(user.groups.values_list("name", flat=True))
    return user._role_names


def is_master(user) -> bool:
    return user.is_authenticated and (user.is_superuser or MASTER_ADMIN in role_names(user))


def has_role(user, *allowed: str) -> bool:
    return user.is_authenticated and user.is_active and (is_master(user) or bool(role_names(user) & set(allowed)))


def require(user, *allowed: str) -> None:
    if not has_role(user, *allowed):
        raise PermissionDenied
