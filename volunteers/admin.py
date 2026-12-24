from django.contrib import admin

from core.admin import KeepAdmin
from volunteers.models import Activity, Participation, Volunteer


@admin.register(Volunteer)
class VolunteerAdmin(KeepAdmin):
    list_display = ("full_name", "email", "city", "organisation", "status")
    list_filter = ("status", "city", "organisation")
    search_fields = ("full_name", "email", "mobile")


class ParticipationInline(admin.TabularInline):
    model = Participation
    extra = 1
    autocomplete_fields = ("volunteer",)


@admin.register(Activity)
class ActivityAdmin(KeepAdmin):
    list_display = ("title", "date", "centre", "organisation", "status", "hours")
    list_filter = ("status", "date")
    search_fields = ("title",)
    inlines = [ParticipationInline]

    @admin.display(description="Total hours")
    def hours(self, activity):
        return activity.total_hours()
