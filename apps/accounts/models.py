from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        SUPERADMIN = "SUPERADMIN", "Soporte / Superadmin"
        ADMIN = "ADMIN", "Administrador"
        OPERATOR = "OPERATOR", "Operador"

    role = models.CharField(
        "Rol",
        max_length=20,
        choices=Role.choices,
        default=Role.OPERATOR,
    )
    venue = models.ForeignKey(
        "venues.Venue",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_members",
        verbose_name="Complejo asignado",
    )
    phone = models.CharField("Teléfono", max_length=30, blank=True)

    class Meta:
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.SUPERADMIN
        super().save(*args, **kwargs)

    @property
    def is_venue_admin(self) -> bool:
        return self.is_superuser or self.role in (
            self.Role.SUPERADMIN,
            self.Role.ADMIN,
        )

    @property
    def is_operator_or_above(self) -> bool:
        return self.is_superuser or self.role in (
            self.Role.SUPERADMIN,
            self.Role.ADMIN,
            self.Role.OPERATOR,
        )

    def __str__(self) -> str:
        full_name = self.get_full_name().strip()
        label = full_name or self.username
        return f"{label} ({self.get_role_display()})"
