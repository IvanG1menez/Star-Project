from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.bookings.models import Booking
from apps.venues.models import Court, OperatingHours, Sport, Venue

User = get_user_model()


class Command(BaseCommand):
    help = "Carga datos iniciales realistas para la demo (complejo, deportes, canchas, usuarios y reservas)."

    def handle(self, *args, **options):
        venue, created = Venue.objects.get_or_create(
            slug="complejo-star",
            defaults={
                "name": "Complejo Deportivo Star",
                "address": "Av. Principal 1250",
                "whatsapp_number": "+54 9 11 5555-0100",
                "currency_symbol": "$",
                "welcome_message": (
                    "¡Hola! Bienvenido a Complejo Deportivo Star. "
                    "Consultá horarios disponibles y reservá tu cancha al instante en:"
                ),
                "min_cancel_hours": 2,
                "max_advance_days": 14,
            },
        )
        action = "creado" if created else "existente"
        self.stdout.write(self.style.SUCCESS(f"Complejo '{venue.name}' ({action})."))

        # Horarios de atención: Lunes a Domingo 09:00 a 23:00
        for day_value, _day_label in OperatingHours.DayOfWeek.choices:
            OperatingHours.objects.get_or_create(
                venue=venue,
                day_of_week=day_value,
                defaults={
                    "open_time": time(9, 0),
                    "close_time": time(23, 0),
                    "is_closed": False,
                },
            )

        # Deportes con duración configurable
        futbol, _ = Sport.objects.get_or_create(
            venue=venue,
            slug="futbol-5",
            defaults={
                "name": "Fútbol 5",
                "slot_duration_minutes": 60,
                "description": "Canchas de césped sintético de última generación. Turnos de 60 min.",
                "icon": "bi-dribbble",
                "display_order": 1,
            },
        )
        padel, _ = Sport.objects.get_or_create(
            venue=venue,
            slug="padel",
            defaults={
                "name": "Pádel",
                "slot_duration_minutes": 90,
                "description": "Canchas panorámicas de blindex con iluminación LED. Turnos de 90 min.",
                "icon": "bi-trophy",
                "display_order": 2,
            },
        )

        # Canchas
        courts_spec = [
            (futbol, "Fútbol 1", Decimal("28000"), "Césped sintético", False, 1),
            (futbol, "Fútbol 2 (Techada)", Decimal("32000"), "Césped sintético", True, 2),
            (padel, "Pádel 1 (Blindex)", Decimal("24000"), "Blindex / Sintético", True, 1),
            (padel, "Pádel 2 (Blindex)", Decimal("24000"), "Blindex / Sintético", True, 2),
            (padel, "Pádel 3 (Exterior)", Decimal("20000"), "Blindex / Sintético", False, 3),
        ]
        courts_by_name = {}
        for sport, name, price, surface, is_indoor, order in courts_spec:
            court, _ = Court.objects.get_or_create(
                venue=venue,
                sport=sport,
                name=name,
                defaults={
                    "price": price,
                    "surface": surface,
                    "is_indoor": is_indoor,
                    "has_lighting": True,
                    "display_order": order,
                },
            )
            courts_by_name[name] = court

        # Usuarios de demo
        self._ensure_user(
            username="soporte",
            password="soporte123",
            first_name="Soporte",
            last_name="Técnico",
            role=User.Role.SUPERADMIN,
            venue=venue,
            is_staff=True,
            is_superuser=True,
        )
        self._ensure_user(
            username="admin",
            password="admin123",
            first_name="Carlos",
            last_name="Dueño",
            role=User.Role.ADMIN,
            venue=venue,
            is_staff=False,
            is_superuser=False,
        )
        operador = self._ensure_user(
            username="operador",
            password="operador123",
            first_name="Lucía",
            last_name="Encargada",
            role=User.Role.OPERATOR,
            venue=venue,
            is_staff=False,
            is_superuser=False,
        )

        # Reservas de ejemplo para hoy y mañana (solo si aún no existen)
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)

        sample_bookings = [
            (
                courts_by_name["Fútbol 1"],
                today,
                time(19, 0),
                time(20, 0),
                "Martín Gómez",
                "+54 9 11 4321-1001",
                "martin.gomez@ejemplo.com",
                Booking.Source.WEB,
                None,
            ),
            (
                courts_by_name["Fútbol 2 (Techada)"],
                today,
                time(20, 0),
                time(21, 0),
                "Diego Fernández",
                "+54 9 11 4321-1002",
                "",
                Booking.Source.LOCAL,
                operador,
            ),
            (
                courts_by_name["Pádel 1 (Blindex)"],
                today,
                time(18, 0),
                time(19, 30),
                "Sofía Pereyra",
                "+54 9 11 4321-1003",
                "sofia.pereyra@ejemplo.com",
                Booking.Source.WHATSAPP,
                None,
            ),
            (
                courts_by_name["Pádel 2 (Blindex)"],
                tomorrow,
                time(19, 30),
                time(21, 0),
                "Nicolás Ruiz",
                "+54 9 11 4321-1004",
                "",
                Booking.Source.WEB,
                None,
            ),
        ]

        created_bookings = 0
        for (
            court,
            b_date,
            start_t,
            end_t,
            c_name,
            c_phone,
            c_email,
            source,
            created_by,
        ) in sample_bookings:
            exists = Booking.objects.filter(
                court=court,
                date=b_date,
                start_time=start_t,
                status__in=Booking.ACTIVE_STATUSES,
            ).exists()
            if not exists:
                Booking.objects.create(
                    venue=venue,
                    court=court,
                    date=b_date,
                    start_time=start_t,
                    end_time=end_t,
                    customer_name=c_name,
                    customer_phone=c_phone,
                    customer_email=c_email,
                    source=source,
                    price_snapshot=court.price,
                    created_by=created_by,
                )
                created_bookings += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo lista: {Sport.objects.count()} deportes, "
                f"{Court.objects.count()} canchas, "
                f"{created_bookings} reservas de ejemplo nuevas."
            )
        )
        self.stdout.write("Usuarios de prueba:")
        self.stdout.write("  - Soporte (Superadmin): soporte / soporte123")
        self.stdout.write("  - Administrador (Dueño): admin / admin123")
        self.stdout.write("  - Operador (Empleado): operador / operador123")

    def _ensure_user(
        self,
        *,
        username: str,
        password: str,
        first_name: str,
        last_name: str,
        role: str,
        venue: Venue,
        is_staff: bool,
        is_superuser: bool,
    ):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "first_name": first_name,
                "last_name": last_name,
                "role": role,
                "venue": venue,
                "is_staff": is_staff,
                "is_superuser": is_superuser,
            },
        )
        if created:
            user.set_password(password)
            user.save()
        return user
