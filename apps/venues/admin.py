from django.contrib import admin

from .models import Court, CourtBlock, OperatingHours, Sport, Venue


class OperatingHoursInline(admin.TabularInline):
    model = OperatingHours
    extra = 0


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "whatsapp_number", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [OperatingHoursInline]


@admin.register(Sport)
class SportAdmin(admin.ModelAdmin):
    list_display = ("name", "venue", "slot_duration_minutes", "is_active", "display_order")
    list_filter = ("venue", "is_active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Court)
class CourtAdmin(admin.ModelAdmin):
    list_display = ("name", "sport", "venue", "price", "is_indoor", "is_active")
    list_filter = ("venue", "sport", "is_active", "is_indoor")


@admin.register(CourtBlock)
class CourtBlockAdmin(admin.ModelAdmin):
    list_display = ("court", "date", "start_time", "end_time", "reason", "created_by")
    list_filter = ("date", "court__sport")
