from django.contrib import admin

from .models import NotificationLog


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "channel", "event_type", "recipient", "status", "booking")
    list_filter = ("channel", "status", "event_type")
    search_fields = ("recipient", "subject", "body")
    readonly_fields = ("created_at",)
