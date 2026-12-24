from core import roles


def site(request):
    user = request.user
    return {
        "is_staff_member": roles.has_role(user, *roles.STAFF_ROLES),
        "can_view_applications": roles.has_role(user, *roles.APPLICATION_VIEWERS),
        "can_view_sanctions": roles.has_role(user, *roles.SANCTION_VIEWERS),
        "can_handle_tickets": roles.has_role(user, *roles.TICKET_AGENTS),
        "can_take_attendance": roles.has_role(user, *roles.TEACHING),
    }
