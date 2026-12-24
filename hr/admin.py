from django.contrib import admin

from core.admin import KeepAdmin
from hr.models import StaffMember


@admin.register(StaffMember)
class StaffMemberAdmin(KeepAdmin):
    list_display = ("full_name", "employee_code", "department", "designation", "office", "status")
    list_filter = ("department", "office", "status")
    search_fields = ("full_name", "employee_code")
