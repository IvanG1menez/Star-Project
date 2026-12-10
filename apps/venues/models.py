from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify


class Venue(models.Model):
    name = models.CharField("Nombre del complejo", max_length=150)
    slug = models.SlugField("Identificador URL", max_length=160, unique=True)
    address = models.CharField("Dirección", max_length=255, blank=True)
    whatsapp_number = models.CharField(
        "WhatsApp del local",
        max_length=30,
        blank=True,
        help_text="Número de contacto o WhatsApp del complejo.",
    )
    currency_symbol = models.CharField("Moneda", max_length=5, default="$")
    welcome_message = models.TextField(
        "Mensaje automático del bot",
        default=(
            "¡Hola! Para consultar horarios disponibles y reservar tu cancha "
            "al instante, ingresá al siguiente link:"
        ),
    )
    min_cancel_hours = models.PositiveIntegerField(
        "Anticipación mínima para cancelar (horas)",
        default=2,
    )
    max_advance_days = models.PositiveIntegerField(
        "Máximo de días para reservar por adelantado",
        default=14,
    )
    is_active = models.BooleanField("Activo", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Complejo"
        verbose_name_plural = "Complejos"
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class OperatingHours(models.Model):
    class DayOfWeek(models.IntegerChoices):
        MONDAY = 0, "Lunes"
        TUESDAY = 1, "Martes"
        WEDNESDAY = 2, "Miércoles"
        THURSDAY = 3, "Jueves"
        FRIDAY = 4, "Viernes"
        SATURDAY = 5, "Sábado"
        SUNDAY = 6, "Domingo"

    venue = models.ForeignKey(
        Venue,
        on_delete=models.CASCADE,
        related_name="operating_hours",
        verbose_name="Complejo",
    )
    day_of_week = models.IntegerField("Día de la semana", choices=DayOfWeek.choices)
    open_time = models.TimeField("Hora de apertura")
    close_time = models.TimeField("Hora de cierre")
    is_closed = models.BooleanField("Cerrado", default=False)

    class Meta:
        verbose_name = "Horario de atención"
        verbose_name_plural = "Horarios de atención"
        ordering = ["venue", "day_of_week"]
        constraints = [
            models.UniqueConstraint(
                fields=["venue", "day_of_week"],
                name="unique_venue_day_hours",
            )
        ]

    def clean(self):
        if not self.is_closed and self.open_time and self.close_time:
            if self.close_time <= self.open_time:
                raise ValidationError(
                    "La hora de cierre debe ser posterior a la hora de apertura."
                )

    def __str__(self) -> str:
        day = self.get_day_of_week_display()
        if self.is_closed:
            return f"{self.venue.name} - {day}: Cerrado"
        return (
            f"{self.venue.name} - {day}: "
            f"{self.open_time:%H:%M} a {self.close_time:%H:%M}"
        )


class Sport(models.Model):
    venue = models.ForeignKey(
        Venue,
        on_delete=models.CASCADE,
        related_name="sports",
        verbose_name="Complejo",
    )
    name = models.CharField("Deporte", max_length=100)
    slug = models.SlugField("Slug", max_length=110, blank=True)
    slot_duration_minutes = models.PositiveIntegerField(
        "Duración del turno (minutos)",
        default=60,
        help_text="Ej: 60 para Fútbol, 90 para Pádel.",
    )
    description = models.CharField("Descripción breve", max_length=200, blank=True)
    icon = models.CharField(
        "Ícono Bootstrap",
        max_length=50,
        default="bi-trophy",
        help_text="Clase de Bootstrap Icons, ej: bi-dribbble, bi-trophy.",
    )
    is_active = models.BooleanField("Activo", default=True)
    display_order = models.PositiveIntegerField("Orden", default=0)

    class Meta:
        verbose_name = "Deporte"
        verbose_name_plural = "Deportes"
        ordering = ["display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["venue", "slug"],
                name="unique_venue_sport_slug",
            )
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.name} ({self.slot_duration_minutes} min)"


class Court(models.Model):
    venue = models.ForeignKey(
        Venue,
        on_delete=models.CASCADE,
        related_name="courts",
        verbose_name="Complejo",
    )
    sport = models.ForeignKey(
        Sport,
        on_delete=models.PROTECT,
        related_name="courts",
        verbose_name="Deporte",
    )
    name = models.CharField("Nombre de la cancha", max_length=100)
    price = models.DecimalField("Precio por turno", max_digits=10, decimal_places=2, default=0)
    surface = models.CharField("Superficie / Tipo", max_length=100, blank=True)
    is_indoor = models.BooleanField("Techada", default=False)
    has_lighting = models.BooleanField("Con iluminación", default=True)
    is_active = models.BooleanField("Activa", default=True)
    display_order = models.PositiveIntegerField("Orden", default=0)

    class Meta:
        verbose_name = "Cancha"
        verbose_name_plural = "Canchas"
        ordering = ["sport", "display_order", "name"]

    def clean(self):
        if self.sport_id and self.venue_id and self.sport.venue_id != self.venue_id:
            raise ValidationError("El deporte seleccionado pertenece a otro complejo.")

    def __str__(self) -> str:
        return f"{self.name} - {self.sport.name}"


class CourtBlock(models.Model):
    court = models.ForeignKey(
        Court,
        on_delete=models.CASCADE,
        related_name="blocks",
        verbose_name="Cancha",
    )
    date = models.DateField("Fecha", db_index=True)
    start_time = models.TimeField("Desde")
    end_time = models.TimeField("Hasta")
    reason = models.CharField("Motivo", max_length=200, default="Mantenimiento")
    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="court_blocks",
        verbose_name="Creado por",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Bloqueo de cancha"
        verbose_name_plural = "Bloqueos de canchas"
        ordering = ["-date", "start_time"]

    def clean(self):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError("La hora de fin debe ser posterior a la hora de inicio.")

    def __str__(self) -> str:
        return (
            f"Bloqueo {self.court.name} ({self.date} "
            f"{self.start_time:%H:%M}-{self.end_time:%H:%M}): {self.reason}"
        )
