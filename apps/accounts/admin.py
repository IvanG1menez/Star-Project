from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "first_name", "last_name", "role", "venue", "is_active")
    list_filter = ("role", "venue", "is_active")
    fieldsets = BaseUserAdmin.fieldsets + (
        (
            "Perfil del Complejo",
            {"fields": ("role", "venue", "phone")},
        ),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        (
            "Perfil del Complejo",
            {"fields": ("role", "venue", "phone")},
        ),
    )
