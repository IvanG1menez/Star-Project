from django.contrib import admin

from .models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "court",
        "date",
        "start_time",
        "end_time",
        "customer_name",
        "customer_phone",
        "status",
        "source",
        "price_snapshot",
    )
    list_filter = ("status", "source", "date", "court__sport", "venue")
    search_fields = ("code", "customer_name", "customer_phone", "customer_email")
    readonly_fields = ("code", "cancel_token", "created_at", "updated_at", "cancelled_at")
