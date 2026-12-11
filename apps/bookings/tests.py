from datetime import time, timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import (
    BookingError,
    cancel_booking,
    create_booking,
    generate_time_slots,
    get_sport_availability_grid,
)
from apps.notifications.models import NotificationLog
from apps.venues.models import Court, CourtBlock, OperatingHours, Sport, Venue


@override_settings(RESEND_API_KEY="", TWILIO_ACCOUNT_SID="", TWILIO_AUTH_TOKEN="")
class BookingEngineTests(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(
            name="Complejo Test",
            slug="complejo-test",
            min_cancel_hours=2,
            max_advance_days=14,
        )
        for day_val, _ in OperatingHours.DayOfWeek.choices:
            OperatingHours.objects.create(
                venue=self.venue,
                day_of_week=day_val,
                open_time=time(9, 0),
                close_time=time(22, 0),
                is_closed=False,
            )

        self.futbol = Sport.objects.create(
            venue=self.venue,
            name="Fútbol 5",
            slug="futbol-5",
            slot_duration_minutes=60,
        )
        self.padel = Sport.objects.create(
            venue=self.venue,
            name="Pádel",
            slug="padel",
            slot_duration_minutes=90,
        )
        self.court_futbol = Court.objects.create(
            venue=self.venue,
            sport=self.futbol,
            name="Fútbol 1",
            price=Decimal("25000"),
        )
        self.court_padel = Court.objects.create(
            venue=self.venue,
            sport=self.padel,
            name="Pádel 1",
            price=Decimal("22000"),
        )
        self.tomorrow = timezone.localdate() + timedelta(days=1)

    def test_generate_time_slots_respects_sport_duration(self):
        slots_60 = generate_time_slots(time(9, 0), time(12, 0), 60)
        self.assertEqual(
            slots_60,
            [(time(9, 0), time(10, 0)), (time(10, 0), time(11, 0)), (time(11, 0), time(12, 0))],
        )

        slots_90 = generate_time_slots(time(9, 0), time(12, 0), 90)
        self.assertEqual(
            slots_90,
            [(time(9, 0), time(10, 30)), (time(10, 30), time(12, 0))],
        )

    def test_create_booking_auto_confirms_and_logs_notifications(self):
        booking = create_booking(
            court=self.court_futbol,
            booking_date=self.tomorrow,
            start_time=time(18, 0),
            customer_name="Juan Pérez",
            customer_phone="+54 9 11 5555-1234",
            customer_email="juan@ejemplo.com",
        )
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(booking.end_time, time(19, 0))
        self.assertEqual(booking.price_snapshot, Decimal("25000"))

        logs = NotificationLog.objects.filter(booking=booking)
        self.assertEqual(logs.count(), 2)
        channels = set(logs.values_list("channel", flat=True))
        self.assertEqual(
            channels,
            {NotificationLog.Channel.WHATSAPP, NotificationLog.Channel.EMAIL},
        )
        self.assertTrue(all(log.status == NotificationLog.Status.SIMULATED for log in logs))

    def test_create_booking_without_email_only_sends_whatsapp(self):
        booking = create_booking(
            court=self.court_padel,
            booking_date=self.tomorrow,
            start_time=time(18, 0),
            customer_name="Ana López",
            customer_phone="+54 9 11 5555-9999",
            customer_email="",
        )
        self.assertEqual(booking.end_time, time(19, 30))
        logs = NotificationLog.objects.filter(booking=booking)
        self.assertEqual(logs.count(), 1)
        self.assertEqual(logs.first().channel, NotificationLog.Channel.WHATSAPP)

    def test_prevents_double_booking_same_slot(self):
        create_booking(
            court=self.court_futbol,
            booking_date=self.tomorrow,
            start_time=time(19, 0),
            customer_name="Cliente 1",
            customer_phone="+5491100001111",
        )
        with self.assertRaises(BookingError):
            create_booking(
                court=self.court_futbol,
                booking_date=self.tomorrow,
                start_time=time(19, 0),
                customer_name="Cliente 2",
                customer_phone="+5491100002222",
            )

    def test_prevents_booking_on_blocked_court(self):
        CourtBlock.objects.create(
            court=self.court_futbol,
            date=self.tomorrow,
            start_time=time(15, 0),
            end_time=time(17, 0),
            reason="Mantenimiento",
        )
        grid = get_sport_availability_grid(self.futbol, self.tomorrow)
        row_15 = next(r for r in grid["rows"] if r["start_time"] == time(15, 0))
        self.assertEqual(row_15["cells"][0].status, "BLOCKED")

        with self.assertRaises(BookingError):
            create_booking(
                court=self.court_futbol,
                booking_date=self.tomorrow,
                start_time=time(15, 0),
                customer_name="Cliente 3",
                customer_phone="+5491100003333",
            )

    def test_cancel_booking_frees_slot_for_rebooking(self):
        booking = create_booking(
            court=self.court_futbol,
            booking_date=self.tomorrow,
            start_time=time(20, 0),
            customer_name="Pedro",
            customer_phone="+5491100004444",
        )
        cancel_booking(booking, by_staff=False)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)

        # Ahora el mismo horario vuelve a estar libre
        booking2 = create_booking(
            court=self.court_futbol,
            booking_date=self.tomorrow,
            start_time=time(20, 0),
            customer_name="Laura",
            customer_phone="+5491100005555",
        )
        self.assertEqual(booking2.status, Booking.Status.CONFIRMED)
