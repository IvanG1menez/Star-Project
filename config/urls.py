from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Gestión de Reservas - Soporte"
admin.site.site_title = "Reservas Admin"
admin.site.index_title = "Panel Técnico de Administración"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("cuenta/", include("apps.accounts.urls")),
    path("panel/", include("apps.dashboard.urls")),
    path("webhooks/", include("apps.notifications.urls")),
    path("", include("apps.bookings.urls")),
]
