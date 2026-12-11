import logging
import re

from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse

from apps.notifications.models import NotificationLog

logger = logging.getLogger(__name__)


def normalize_whatsapp_number(phone: str) -> str:
    """Normaliza un número al formato 'whatsapp:+...' requerido por Twilio."""
    raw = (phone or "").strip()
    if raw.startswith("whatsapp:"):
        raw = raw[len("whatsapp:") :]
    cleaned = re.sub(r"[^\d+]", "", raw)
    if cleaned and not cleaned.startswith("+"):
        cleaned = f"+{cleaned}"
    return f"whatsapp:{cleaned}" if cleaned else ""


def get_booking_manage_url(booking) -> str:
    try:
        path = reverse("bookings:detail", kwargs={"token": booking.cancel_token})
    except Exception:
        path = f"/reserva/{booking.cancel_token}/"
    return f"{settings.SITE_URL}{path}"


def send_email(
    *,
    recipient: str,
    subject: str,
    html_body: str,
    text_body: str,
    event_type: str,
    booking=None,
) -> NotificationLog:
    """Envía email vía Resend si hay API key configurada; si no, registra envío simulado."""
    api_key = getattr(settings, "RESEND_API_KEY", "").strip()
    from_email = getattr(settings, "RESEND_FROM_EMAIL", "Reservas <onboarding@resend.dev>")

    if not api_key:
        return NotificationLog.objects.create(
            booking=booking,
            channel=NotificationLog.Channel.EMAIL,
            event_type=event_type,
            recipient=recipient,
            subject=subject,
            body=text_body,
            status=NotificationLog.Status.SIMULATED,
            provider_response="RESEND_API_KEY no configurada (modo demo simulado).",
        )

    try:
        import resend

        resend.api_key = api_key
        response = resend.Emails.send(
            {
                "from": from_email,
                "to": [recipient],
                "subject": subject,
                "html": html_body,
                "text": text_body,
            }
        )
        return NotificationLog.objects.create(
            booking=booking,
            channel=NotificationLog.Channel.EMAIL,
            event_type=event_type,
            recipient=recipient,
            subject=subject,
            body=text_body,
            status=NotificationLog.Status.SENT,
            provider_response=str(response),
        )
    except Exception as exc:
        logger.exception("Error enviando email vía Resend a %s", recipient)
        return NotificationLog.objects.create(
            booking=booking,
            channel=NotificationLog.Channel.EMAIL,
            event_type=event_type,
            recipient=recipient,
            subject=subject,
            body=text_body,
            status=NotificationLog.Status.FAILED,
            provider_response=str(exc),
        )


def send_whatsapp(
    *,
    recipient: str,
    body: str,
    event_type: str,
    subject: str = "",
    booking=None,
) -> NotificationLog:
    """Envía WhatsApp vía Twilio si hay credenciales configuradas; si no, registra envío simulado."""
    account_sid = getattr(settings, "TWILIO_ACCOUNT_SID", "").strip()
    auth_token = getattr(settings, "TWILIO_AUTH_TOKEN", "").strip()
    whatsapp_from = getattr(settings, "TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886").strip()
    to_whatsapp = normalize_whatsapp_number(recipient)

    if not account_sid or not auth_token:
        return NotificationLog.objects.create(
            booking=booking,
            channel=NotificationLog.Channel.WHATSAPP,
            event_type=event_type,
            recipient=to_whatsapp or recipient,
            subject=subject,
            body=body,
            status=NotificationLog.Status.SIMULATED,
            provider_response="Credenciales de Twilio no configuradas (modo demo simulado).",
        )

    try:
        from twilio.rest import Client

        client = Client(account_sid, auth_token)
        msg = client.messages.create(
            from_=whatsapp_from,
            to=to_whatsapp,
            body=body,
        )
        return NotificationLog.objects.create(
            booking=booking,
            channel=NotificationLog.Channel.WHATSAPP,
            event_type=event_type,
            recipient=to_whatsapp,
            subject=subject,
            body=body,
            status=NotificationLog.Status.SENT,
            provider_response=f"SID={msg.sid} status={msg.status}",
        )
    except Exception as exc:
        logger.exception("Error enviando WhatsApp vía Twilio a %s", to_whatsapp)
        return NotificationLog.objects.create(
            booking=booking,
            channel=NotificationLog.Channel.WHATSAPP,
            event_type=event_type,
            recipient=to_whatsapp or recipient,
            subject=subject,
            body=body,
            status=NotificationLog.Status.FAILED,
            provider_response=str(exc),
        )


def notify_booking_confirmed(booking) -> list[NotificationLog]:
    """Envía confirmación automática por WhatsApp y (si tiene email) comprobante vía Resend."""
    logs: list[NotificationLog] = []
    manage_url = get_booking_manage_url(booking)
    venue = booking.venue
    price_str = f"{venue.currency_symbol}{booking.price_snapshot:,.0f}".replace(",", ".")

    wa_body = (
        f"✅ *Reserva confirmada — {venue.name}*\n"
        f"Código: *{booking.code}*\n"
        f"Deporte: {booking.court.sport.name}\n"
        f"Cancha: {booking.court.name}\n"
        f"Fecha: {booking.date:%d/%m/%Y}\n"
        f"Horario: {booking.start_time:%H:%M} a {booking.end_time:%H:%M} hs\n"
        f"Valor en local: {price_str}\n\n"
        f"Ver comprobante o cancelar:\n{manage_url}"
    )
    logs.append(
        send_whatsapp(
            recipient=booking.customer_phone,
            subject=f"Confirmación {booking.code}",
            body=wa_body,
            event_type=NotificationLog.EventType.BOOKING_CONFIRMED,
            booking=booking,
        )
    )

    if booking.customer_email:
        context = {
            "booking": booking,
            "venue": venue,
            "manage_url": manage_url,
            "price_str": price_str,
        }
        html_body = render_to_string("emails/booking_confirmed.html", context)
        text_body = (
            f"Reserva confirmada en {venue.name}\n"
            f"Código: {booking.code}\n"
            f"Cancha: {booking.court.name} ({booking.court.sport.name})\n"
            f"Fecha: {booking.date:%d/%m/%Y} de {booking.start_time:%H:%M} a {booking.end_time:%H:%M} hs\n"
            f"Valor en local: {price_str}\n"
            f"Ver comprobante o cancelar: {manage_url}"
        )
        logs.append(
            send_email(
                recipient=booking.customer_email,
                subject=f"Comprobante de reserva {booking.code} - {venue.name}",
                html_body=html_body,
                text_body=text_body,
                event_type=NotificationLog.EventType.BOOKING_CONFIRMED,
                booking=booking,
            )
        )

    return logs


def notify_booking_cancelled(booking) -> list[NotificationLog]:
    """Envía aviso de cancelación por WhatsApp y (si tiene email) vía Resend."""
    logs: list[NotificationLog] = []
    venue = booking.venue

    wa_body = (
        f"❌ *Reserva cancelada — {venue.name}*\n"
        f"Código: *{booking.code}*\n"
        f"Cancha: {booking.court.name} ({booking.court.sport.name})\n"
        f"Turno liberado: {booking.date:%d/%m/%Y} {booking.start_time:%H:%M} hs.\n\n"
        f"Si querés reservar otro horario ingresá en:\n{settings.SITE_URL}/"
    )
    logs.append(
        send_whatsapp(
            recipient=booking.customer_phone,
            subject=f"Cancelación {booking.code}",
            body=wa_body,
            event_type=NotificationLog.EventType.BOOKING_CANCELLED,
            booking=booking,
        )
    )

    if booking.customer_email:
        context = {
            "booking": booking,
            "venue": venue,
            "site_url": f"{settings.SITE_URL}/",
        }
        html_body = render_to_string("emails/booking_cancelled.html", context)
        text_body = (
            f"Tu reserva {booking.code} en {venue.name} "
            f"({booking.court.name} - {booking.date:%d/%m/%Y} {booking.start_time:%H:%M} hs) "
            f"fue cancelada. Podés volver a reservar en {settings.SITE_URL}/"
        )
        logs.append(
            send_email(
                recipient=booking.customer_email,
                subject=f"Reserva cancelada {booking.code} - {venue.name}",
                html_body=html_body,
                text_body=text_body,
                event_type=NotificationLog.EventType.BOOKING_CANCELLED,
                booking=booking,
            )
        )

    return logs


def build_bot_reply_text(venue, sender: str = "", incoming_text: str = "") -> str:
    """Construye la respuesta automática del bot de WhatsApp que redirige a la web."""
    sports_qs = venue.sports.filter(is_active=True).order_by("display_order", "name")
    sports_lines = [
        f"• {s.name} ({s.slot_duration_minutes} min): {settings.SITE_URL}/reservar/{s.slug}/"
        for s in sports_qs
    ]
    sports_block = "\n".join(sports_lines)

    reply = (
        f"{venue.welcome_message}\n"
        f"👉 {settings.SITE_URL}/\n\n"
        f"Accesos directos por deporte:\n{sports_block}"
    )

    NotificationLog.objects.create(
        channel=NotificationLog.Channel.WHATSAPP,
        event_type=NotificationLog.EventType.BOT_AUTO_REPLY,
        recipient=sender or "cliente-whatsapp",
        subject=f"Mensaje entrante: {(incoming_text or 'Hola')[:80]}",
        body=reply,
        status=NotificationLog.Status.SIMULATED
        if not getattr(settings, "TWILIO_ACCOUNT_SID", "").strip()
        else NotificationLog.Status.SENT,
        provider_response="Respuesta automática TwiML generada.",
    )
    return reply
