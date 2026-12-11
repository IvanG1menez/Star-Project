from django.test import TestCase, override_settings
from django.urls import reverse

from apps.notifications.models import NotificationLog
from apps.venues.models import Sport, Venue


@override_settings(
    SITE_URL="http://localhost:8001",
    TWILIO_ACCOUNT_SID="",
    TWILIO_AUTH_TOKEN="",
)
class TwilioWebhookTests(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(
            name="Complejo Star",
            slug="complejo-star",
            welcome_message="Hola! Reservá tu cancha online en:",
        )
        Sport.objects.create(
            venue=self.venue,
            name="Pádel",
            slug="padel",
            slot_duration_minutes=90,
        )

    def test_whatsapp_webhook_returns_twiml_with_booking_link(self):
        url = reverse("notifications:twilio_whatsapp_webhook")
        response = self.client.post(
            url,
            data={"From": "whatsapp:+5491155551111", "Body": "Hola quiero reservar"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/xml")
        content = response.content.decode("utf-8")
        self.assertIn("<Response><Message>", content)
        self.assertIn("http://localhost:8001/", content)
        self.assertIn("/reservar/padel/", content)

        log = NotificationLog.objects.filter(
            event_type=NotificationLog.EventType.BOT_AUTO_REPLY
        ).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.recipient, "whatsapp:+5491155551111")
