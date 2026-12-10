from django.contrib import admin
from django.urls import path

admin.site.site_header = "Gestión de Reservas - Soporte"
admin.site.site_title = "Reservas Admin"
admin.site.index_title = "Panel Técnico de Administración"

urlpatterns = [
    path("django-admin/", admin.site.urls),
]
