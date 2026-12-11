from django.urls import path

from . import views

app_name = "bookings"

urlpatterns = [
    path("", views.home, name="home"),
    path("reservar/<slug:sport_slug>/", views.sport_schedule, name="sport_schedule"),
    path("reservar/<slug:sport_slug>/confirmar/", views.confirm_booking, name="confirm"),
    path("reserva/<uuid:token>/", views.booking_detail, name="detail"),
    path("reserva/<uuid:token>/cancelar/", views.booking_cancel_public, name="cancel"),
]
