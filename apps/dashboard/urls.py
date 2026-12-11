from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    # Panel Operativo (Operadores + Administradores)
    path("", views.agenda_view, name="agenda"),
    path("reservas/crear/", views.create_staff_booking, name="create_staff_booking"),
    path("reservas/<int:booking_id>/estado/", views.change_booking_status, name="change_status"),
    path("reservas/", views.bookings_list_view, name="bookings_list"),
    path("bloqueos/", views.blocks_list_view, name="blocks_list"),
    path("bloqueos/<int:block_id>/eliminar/", views.delete_block, name="delete_block"),
    # Panel de Administración (Solo Administradores / Dueños)
    path("admin/", views.admin_overview, name="admin_overview"),
    path("admin/deportes/", views.sports_manage, name="sports_manage"),
    path("admin/canchas/", views.courts_manage, name="courts_manage"),
    path("admin/complejo/", views.venue_settings_view, name="venue_settings"),
    path("admin/operadores/", views.operators_manage, name="operators_manage"),
    path("admin/notificaciones/", views.notifications_center, name="notifications_center"),
]
