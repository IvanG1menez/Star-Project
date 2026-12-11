from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.bookings.models import Booking
from apps.venues.models import Court, OperatingHours, Sport, Venue

User = get_user_model()


@override_settings(RESEND_API_KEY="", TWILIO_ACCOUNT_SID="", TWILIO_AUTH_TOKEN="")
class EndToEndFlowsAndPermissionsTests(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(
            name="Complejo Star",
            slug="complejo-star",
            min_cancel_hours=2,
            max_advance_days=14,
        )
        for day_val, _ in OperatingHours.DayOfWeek.choices:
            OperatingHours.objects.create(
                venue=self.venue,
                day_of_week=day_val,
                open_time=time(9, 0),
                close_time=time(23, 0),
                is_closed=False,
            )

        self.sport = Sport.objects.create(
            venue=self.venue,
            name="Pádel",
            slug="padel",
            slot_duration_minutes=90,
        )
        self.court = Court.objects.create(
            venue=self.venue,
            sport=self.sport,
            name="Pádel 1",
            price=Decimal("24000"),
        )
        self.operator = User.objects.create_user(
            username="op1",
            password="password123",
            role=User.Role.OPERATOR,
            venue=self.venue,
        )
        self.admin = User.objects.create_user(
            username="adm1",
            password="password123",
            role=User.Role.ADMIN,
            venue=self.venue,
        )
        self.tomorrow = timezone.localdate() + timedelta(days=1)

    def test_public_booking_full_flow_without_login(self):
        # 1. Home pública
        res_home = self.client.get(reverse("bookings:home"))
        self.assertEqual(res_home.status_code, 200)
        self.assertContains(res_home, "Pádel")

        # 2. Horarios del deporte (incluyendo petición HTMX)
        schedule_url = reverse("bookings:sport_schedule", kwargs={"sport_slug": "padel"})
        res_sched = self.client.get(
            f"{schedule_url}?date={self.tomorrow.isoformat()}",
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(res_sched.status_code, 200)
        self.assertContains(res_sched, "18:00 - 19:30")

        # 3. Confirmar reserva pública (sin cuenta)
        confirm_url = reverse("bookings:confirm", kwargs={"sport_slug": "padel"})
        res_post = self.client.post(
            confirm_url,
            data={
                "court": self.court.id,
                "date": self.tomorrow.isoformat(),
                "time": "18:00",
                "customer_name": "Carlos Cliente",
                "customer_phone": "+54 9 11 5555-7777",
                "customer_email": "carlos@ejemplo.com",
                "notes": "Sin notas",
            },
        )
        self.assertEqual(res_post.status_code, 302)
        booking = Booking.objects.get(customer_name="Carlos Cliente")
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)

        # 4. Comprobante y cancelación por token
        detail_url = reverse("bookings:detail", kwargs={"token": booking.cancel_token})
        res_detail = self.client.get(detail_url)
        self.assertEqual(res_detail.status_code, 200)
        self.assertContains(res_detail, booking.code)

        cancel_url = reverse("bookings:cancel", kwargs={"token": booking.cancel_token})
        res_cancel = self.client.post(cancel_url)
        self.assertEqual(res_cancel.status_code, 302)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)

    def test_role_permissions_for_operator_vs_admin(self):
        # Anónimo redirige a login
        res_anon = self.client.get(reverse("dashboard:agenda"))
        self.assertEqual(res_anon.status_code, 302)

        # Operador accede a Agenda, pero recibe 403 en Panel de Administración
        self.client.login(username="op1", password="password123")
        self.assertEqual(self.client.get(reverse("dashboard:agenda")).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:bookings_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:admin_overview")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:sports_manage")).status_code, 403)

        # Operador puede cargar turno manual desde la agenda
        res_staff = self.client.post(
            reverse("dashboard:create_staff_booking"),
            data={
                "court_id": self.court.id,
                "date": self.tomorrow.isoformat(),
                "start_time": "19:30",
                "customer_name": "Reserva Mostrador",
                "customer_phone": "+5491166668888",
                "source": Booking.Source.LOCAL,
            },
        )
        self.assertEqual(res_staff.status_code, 302)
        self.assertTrue(Booking.objects.filter(customer_name="Reserva Mostrador").exists())

        # Administrador accede a todas las secciones administrativas y simulador
        self.client.logout()
        self.client.login(username="adm1", password="password123")
        for url_name in [
            "dashboard:admin_overview",
            "dashboard:sports_manage",
            "dashboard:courts_manage",
            "dashboard:venue_settings",
            "dashboard:operators_manage",
            "dashboard:notifications_center",
        ]:
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 200)

        # Simulador de Bot WhatsApp
        res_bot = self.client.post(
            reverse("dashboard:notifications_center"),
            data={
                "action": "simulate_bot",
                "sender": "+5491199990000",
                "message": "Hola quiero turno",
            },
        )
        self.assertEqual(res_bot.status_code, 200)
        self.assertContains(res_bot, "/reservar/padel/")
