from django.contrib import admin

from core.admin import KeepAdmin
from scholarship.models import Scheme, SchemeDocument


class SchemeDocumentInline(admin.TabularInline):
    model = SchemeDocument
    extra = 0


@admin.register(Scheme)
class SchemeAdmin(KeepAdmin):
    list_display = ("name", "academic_year", "is_open", "closes_on")
    list_filter = ("academic_year", "is_open")
    inlines = [SchemeDocumentInline]
