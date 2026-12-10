from django.db import models


class NotificationLog(models.Model):
    class Channel(models.TextChoices):
        EMAIL = "EMAIL", "Email (Resend)"
        WHATSAPP = "WHATSAPP", "WhatsApp (Twilio)"

    class Status(models.TextChoices):
        SENT = "SENT", "Enviado"
        SIMULATED = "SIMULATED", "Simulado (Demo)"
        FAILED = "FAILED", "Error"

    class EventType(models.TextChoices):
        BOOKING_CONFIRMED = "BOOKING_CONFIRMED", "Confirmación de reserva"
        BOOKING_CANCELLED = "BOOKING_CANCELLED", "Cancelación de reserva"
        BOT_AUTO_REPLY = "BOT_AUTO_REPLY", "Respuesta automática Bot WhatsApp"

    booking = models.ForeignKey(
        "bookings.Booking",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
        verbose_name="Reserva asociada",
    )
    channel = models.CharField("Canal", max_length=20, choices=Channel.choices)
    event_type = models.CharField(
        "Evento",
        max_length=30,
        choices=EventType.choices,
        default=EventType.BOOKING_CONFIRMED,
    )
    recipient = models.CharField("Destinatario", max_length=160)
    subject = models.CharField("Asunto / Resumen", max_length=200, blank=True)
    body = models.TextField("Contenido")
    status = models.CharField("Estado", max_length=20, choices=Status.choices)
    provider_response = models.TextField("Respuesta del proveedor", blank=True)
    created_at = models.DateTimeField("Fecha", auto_now_add=True)

    class Meta:
        verbose_name = "Registro de notificación"
        verbose_name_plural = "Registros de notificaciones"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"[{self.get_channel_display()}] {self.recipient} ({self.get_status_display()})"
