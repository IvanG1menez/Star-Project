from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("twilio/whatsapp/", views.twilio_whatsapp_webhook, name="twilio_whatsapp_webhook"),
]
