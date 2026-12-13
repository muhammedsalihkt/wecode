from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import (
    User,
    CustomerProfile,
    OwnerApplication,
    OwnerProfile,
    EmailVerificationToken,
    PasswordResetToken,
    LoginActivity,
)


@admin.register(User)
class UserAdmin(ModelAdmin):
    list_display = (
        "email",
        "first_name",
        "last_name",
        "is_email_verified",
        "is_active",
        "is_staff",
    )

    search_fields = ("email", "first_name", "last_name")
    list_filter = (
        "is_active",
        "is_email_verified",
        "is_staff",
    )


@admin.register(CustomerProfile)
class CustomerProfileAdmin(ModelAdmin):
    list_display = (
        "user",
        "default_city",
        "default_district",
    )

    search_fields = (
        "user__email",
    )


@admin.register(OwnerApplication)
class OwnerApplicationAdmin(ModelAdmin):
    list_display = (
        "business_name",
        "owner_name",
        "application_status",
        "submitted_at",
    )

    list_filter = (
        "application_status",
        "city",
        "state",
    )

    search_fields = (
        "business_name",
        "owner_name",
        "business_email",
    )


@admin.register(OwnerProfile)
class OwnerProfileAdmin(ModelAdmin):
    list_display = (
        "business_name",
        "owner_name",
        "is_verified",
        "verified_at",
    )

    list_filter = (
        "is_verified",
    )

    search_fields = (
        "business_name",
        "owner_name",
    )


@admin.register(LoginActivity)
class LoginActivityAdmin(ModelAdmin):
    list_display = (
        "user",
        "login_success",
        "login_at",
    )

    list_filter = (
        "login_success",
    )


@admin.register(EmailVerificationToken)
class EmailVerificationTokenAdmin(ModelAdmin):
    pass


@admin.register(PasswordResetToken)
class PasswordResetTokenAdmin(ModelAdmin):
    pass