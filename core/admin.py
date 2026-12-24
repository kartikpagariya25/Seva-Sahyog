from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group

from core.models import AccessLog, ConsentRecord, PartnerOrganisation, SevaSettings, User


class KeepAdmin(admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False


class ReadOnlyAdmin(KeepAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class NewUserForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ("email", "full_name")


class EditUserForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"
        field_classes = {"email": forms.EmailField}


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = EditUserForm
    add_form = NewUserForm
    list_display = ("email", "full_name", "role_list", "is_active", "last_login")
    list_filter = ("groups", "is_active")
    search_fields = ("email", "full_name")
    ordering = ("email",)
    filter_horizontal = ("groups",)
    readonly_fields = ("last_login", "is_staff")
    fieldsets = (
        (None, {"fields": ("email", "full_name", "password")}),
        ("Access", {"fields": ("is_active", "groups", "is_staff", "last_login")}),
    )
    add_fieldsets = ((None, {"fields": ("email", "full_name", "usable_password", "password1", "password2", "groups")}),)

    @admin.display(description="Roles")
    def role_list(self, user):
        return ", ".join(group.name for group in user.groups.all())

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("groups")

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.unregister(Group)


@admin.register(SevaSettings)
class SettingsAdmin(KeepAdmin):
    def has_add_permission(self, request):
        return not SevaSettings.objects.exists() and super().has_add_permission(request)


@admin.register(PartnerOrganisation)
class PartnerAdmin(KeepAdmin):
    list_display = ("name", "organisation_type", "city", "contact_person")
    list_filter = ("organisation_type",)
    search_fields = ("name", "city")


@admin.register(ConsentRecord)
class ConsentAdmin(ReadOnlyAdmin):
    list_display = ("reference", "user", "purpose", "consent_version", "given_at")
    search_fields = ("reference", "user__email")


@admin.register(AccessLog)
class AccessLogAdmin(ReadOnlyAdmin):
    list_display = ("accessed_at", "user", "record", "field", "ip_address")
