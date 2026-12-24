from django.contrib import admin

from core import roles
from core.admin import KeepAdmin, ReadOnlyAdmin
from core.models import User
from education.models import Attendance, AttendanceEntry, Batch, Centre, Enrolment, Learner, Placement


@admin.register(Centre)
class CentreAdmin(KeepAdmin):
    list_display = ("name", "centre_type", "city", "active")
    list_filter = ("centre_type", "city", "active")
    search_fields = ("name", "locality")


@admin.register(Batch)
class BatchAdmin(KeepAdmin):
    list_display = ("name", "centre", "batch_type", "standard", "trade", "teacher", "status")
    list_filter = ("batch_type", "status", "centre", "academic_year")
    search_fields = ("name",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "teacher":
            kwargs["queryset"] = User.objects.filter(groups__name=roles.TEACHER, is_active=True)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Learner)
class LearnerAdmin(KeepAdmin):
    list_display = ("full_name", "centre", "school_name", "guardian_name", "guardian_consent")
    list_filter = ("centre", "gender")
    search_fields = ("full_name", "guardian_name")


@admin.register(Enrolment)
class EnrolmentAdmin(admin.ModelAdmin):
    list_display = ("learner", "batch", "status", "enrolled_on")
    list_filter = ("status", "batch")
    search_fields = ("learner__full_name",)
    autocomplete_fields = ("learner", "batch")


class EntryInline(admin.TabularInline):
    model = AttendanceEntry
    extra = 0
    can_delete = False


@admin.register(Attendance)
class AttendanceAdmin(ReadOnlyAdmin):
    list_display = ("batch", "date", "topic", "present", "marked_by")
    list_filter = ("batch", "date")
    inlines = [EntryInline]

    @admin.display(description="Present")
    def present(self, record):
        return record.entries.filter(present=True).count()


@admin.register(Placement)
class PlacementAdmin(KeepAdmin):
    list_display = ("learner", "employer", "job_title", "joined_on", "status")
    list_filter = ("status", "employer")
    autocomplete_fields = ("learner",)
