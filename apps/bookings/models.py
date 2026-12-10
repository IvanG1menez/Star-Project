import secrets
import string
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


def generate_booking_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(alphabet) for _ in range(5))
    return f"RES-{suffix}"


class Booking(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "CONFIRMED", "Confirmada"
        COMPLETED = "COMPLETED", "Completada"
        CANCELLED = "CANCELLED", "Cancelada"
        NO_SHOW = "NO_SHOW", "No se presentó"

    class Source(models.TextChoices):
        WEB = "WEB", "Web"
        WHATSAPP = "WHATSAPP", "WhatsApp"
        LOCAL = "LOCAL", "Local / Mostrador"

    ACTIVE_STATUSES = (Status.CONFIRMED, Status.COMPLETED)

    code = models.CharField(
        "Código de reserva",
        max_length=16,
        unique=True,
        editable=False,
    )
    cancel_token = models.UUIDField(
        "Token de autogestión",
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    venue = models.ForeignKey(
        "venues.Venue",
        on_delete=models.PROTECT,
        related_name="bookings",
        verbose_name="Complejo",
    )
    court = models.ForeignKey(
        "venues.Court",
        on_delete=models.PROTECT,
        related_name="bookings",
        verbose_name="Cancha",
    )
    date = models.DateField("Fecha", db_index=True)
    start_time = models.TimeField("Hora de inicio")
    end_time = models.TimeField("Hora de fin")

    # Datos mínimos del cliente (sin registro / cuenta obligatoria)
    customer_name = models.CharField("Nombre del cliente", max_length=120)
    customer_phone = models.CharField("WhatsApp / Teléfono", max_length=30)
    customer_email = models.EmailField("Email (opcional)", blank=True)

    status = models.CharField(
        "Estado",
        max_length=20,
        choices=Status.choices,
        default=Status.CONFIRMED,
        db_index=True,
    )
    source = models.CharField(
        "Origen",
        max_length=20,
        choices=Source.choices,
        default=Source.WEB,
    )
    price_snapshot = models.DecimalField(
        "Precio del turno",
        max_digits=10,
        decimal_places=2,
        default=0,
    )
    notes = models.TextField("Observaciones", blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_bookings",
        verbose_name="Cargada por",
    )
    created_at = models.DateTimeField("Creada el", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizada el", auto_now=True)
    cancelled_at = models.DateTimeField("Cancelada el", null=True, blank=True)

    class Meta:
        verbose_name = "Reserva"
        verbose_name_plural = "Reservas"
        ordering = ["date", "start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["court", "date", "start_time"],
                condition=Q(status__in=["CONFIRMED", "COMPLETED"]),
                name="unique_active_booking_slot",
            )
        ]

    def clean(self):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError("La hora de fin debe ser posterior a la hora de inicio.")
        if self.court_id and self.venue_id and self.court.venue_id != self.venue_id:
            raise ValidationError("La cancha no corresponde al complejo seleccionado.")

    def save(self, *args, **kwargs):
        if not self.code:
            candidate = generate_booking_code()
            while Booking.objects.filter(code=candidate).exists():
                candidate = generate_booking_code()
            self.code = candidate
        if self.court_id and not self.venue_id:
            self.venue = self.court.venue
        super().save(*args, **kwargs)

    @property
    def is_active(self) -> bool:
        return self.status in self.ACTIVE_STATUSES

    def __str__(self) -> str:
        return (
            f"{self.code} | {self.court.name} "
            f"({self.date} {self.start_time:%H:%M}-{self.end_time:%H:%M}) - {self.customer_name}"
        )
