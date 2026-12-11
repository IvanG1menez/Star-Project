from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.notifications.services import build_bot_reply_text
from apps.venues.models import Venue


@csrf_exempt
@require_POST
def twilio_whatsapp_webhook(request):
    """
    Webhook entrante para Twilio WhatsApp.
    Responde automáticamente con TwiML redirigiendo al portal web de reservas.
    """
    sender = request.POST.get("From", "whatsapp:desconocido")
    incoming_body = request.POST.get("Body", "").strip()

    venue = Venue.objects.filter(is_active=True).first()
    if venue is None:
        reply_text = "Hola, en este momento no hay complejos activos para reservar."
    else:
        reply_text = build_bot_reply_text(venue, sender=sender, incoming_text=incoming_body)

    twiml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f"<Response><Message>{escape(reply_text)}</Message></Response>"
    )
    return HttpResponse(twiml, content_type="application/xml")
