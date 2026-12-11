from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.bookings.models import Booking
from apps.notifications.services import notify_booking_cancelled, notify_booking_confirmed
from apps.venues.models import Court, CourtBlock, OperatingHours, Sport, Venue


class BookingError(Exception):
    """Error de negocio al crear, cancelar o modificar una reserva."""


@dataclass(frozen=True)
class TimeSlotCell:
    court: Court
    date: date
    start_time: time
    end_time: time
    status: str  # AVAILABLE | BOOKED | BLOCKED | PAST
    booking: Booking | None = None
    block: CourtBlock | None = None

    @property
    def is_available(self) -> bool:
        return self.status == "AVAILABLE"


def get_active_venue(slug: str | None = None) -> Venue | None:
    qs = Venue.objects.filter(is_active=True)
    if slug:
        return qs.filter(slug=slug).first()
    return qs.first()


def get_operating_hours(venue: Venue, target_date: date) -> OperatingHours | None:
    return OperatingHours.objects.filter(
        venue=venue,
        day_of_week=target_date.weekday(),
    ).first()


def generate_time_slots(
    open_time: time,
    close_time: time,
    duration_minutes: int,
) -> list[tuple[time, time]]:
    """Genera franjas horarias consecutivas dentro del horario de atención."""
    if duration_minutes <= 0 or close_time <= open_time:
        return []

    base_day = date(2000, 1, 1)
    cursor = datetime.combine(base_day, open_time)
    limit = datetime.combine(base_day, close_time)
    delta = timedelta(minutes=duration_minutes)

    slots: list[tuple[time, time]] = []
    while cursor + delta <= limit:
        end_dt = cursor + delta
        slots.append((cursor.time(), end_dt.time()))
        cursor = end_dt
    return slots


def _overlaps(start_a: time, end_a: time, start_b: time, end_b: time) -> bool:
    return start_a < end_b and end_a > start_b


def get_sport_availability_grid(
    sport: Sport,
    target_date: date,
    *,
    include_past: bool = False,
) -> dict:
    """
    Devuelve la matriz completa de disponibilidad para un deporte y fecha:
    - is_closed: bool
    - slots: lista de (start_time, end_time)
    - courts: lista de Court activas del deporte
    - rows: lista de dicts {start_time, end_time, cells: [TimeSlotCell, ...]}
    """
    venue = sport.venue
    op_hours = get_operating_hours(venue, target_date)
    courts = list(
        Court.objects.filter(venue=venue, sport=sport, is_active=True)
        .select_related("sport", "venue")
        .order_by("display_order", "name")
    )

    if not op_hours or op_hours.is_closed or not courts:
        return {
            "is_closed": True if (not op_hours or op_hours.is_closed) else False,
            "operating_hours": op_hours,
            "slots": [],
            "courts": courts,
            "rows": [],
        }

    all_slots = generate_time_slots(
        op_hours.open_time,
        op_hours.close_time,
        sport.slot_duration_minutes,
    )

    court_ids = [c.id for c in courts]
    active_bookings = list(
        Booking.objects.filter(
            court_id__in=court_ids,
            date=target_date,
            status__in=Booking.ACTIVE_STATUSES,
        ).select_related("court", "court__sport")
    )
    blocks = list(
        CourtBlock.objects.filter(
            court_id__in=court_ids,
            date=target_date,
        ).select_related("court")
    )

    bookings_by_court: dict[int, list[Booking]] = {cid: [] for cid in court_ids}
    for b in active_bookings:
        bookings_by_court[b.court_id].append(b)

    blocks_by_court: dict[int, list[CourtBlock]] = {cid: [] for cid in court_ids}
    for bl in blocks:
        blocks_by_court[bl.court_id].append(bl)

    now_local = timezone.localtime()
    today_local = now_local.date()

    rows = []
    visible_slots = []
    for start_t, end_t in all_slots:
        is_past = target_date < today_local or (
            target_date == today_local and start_t <= now_local.time()
        )
        if is_past and not include_past:
            continue

        visible_slots.append((start_t, end_t))
        cells: list[TimeSlotCell] = []
        for court in courts:
            matched_booking = next(
                (
                    b
                    for b in bookings_by_court[court.id]
                    if _overlaps(start_t, end_t, b.start_time, b.end_time)
                ),
                None,
            )
            matched_block = next(
                (
                    bl
                    for bl in blocks_by_court[court.id]
                    if _overlaps(start_t, end_t, bl.start_time, bl.end_time)
                ),
                None,
            )

            if matched_booking:
                cell_status = "BOOKED"
            elif matched_block:
                cell_status = "BLOCKED"
            elif is_past:
                cell_status = "PAST"
            else:
                cell_status = "AVAILABLE"

            cells.append(
                TimeSlotCell(
                    court=court,
                    date=target_date,
                    start_time=start_t,
                    end_time=end_t,
                    status=cell_status,
                    booking=matched_booking,
                    block=matched_block,
                )
            )

        rows.append(
            {
                "start_time": start_t,
                "end_time": end_t,
                "cells": cells,
            }
        )

    return {
        "is_closed": False,
        "operating_hours": op_hours,
        "slots": visible_slots,
        "courts": courts,
        "rows": rows,
    }


def create_booking(
    *,
    court: Court,
    booking_date: date,
    start_time: time,
    customer_name: str,
    customer_phone: str,
    customer_email: str = "",
    source: str = Booking.Source.WEB,
    notes: str = "",
    created_by=None,
    by_staff: bool = False,
    send_notifications: bool = True,
) -> Booking:
    """
    Crea una reserva aprobada automáticamente (status=CONFIRMED) con protección
    transaccional contra solapamiento y doble reserva.
    """
    customer_name = (customer_name or "").strip()
    customer_phone = (customer_phone or "").strip()
    customer_email = (customer_email or "").strip()

    if not customer_name:
        raise BookingError("Ingresá un nombre para identificar la reserva.")
    if not customer_phone:
        raise BookingError("Ingresá un número de WhatsApp o teléfono.")

    if not court.is_active or not court.sport.is_active:
        raise BookingError("La cancha o deporte seleccionado no está disponible.")

    venue = court.venue
    now_local = timezone.localtime()
    today_local = now_local.date()

    if not by_staff:
        if booking_date < today_local:
            raise BookingError("No se puede reservar en una fecha pasada.")
        if booking_date == today_local and start_time <= now_local.time():
            raise BookingError("Ese horario ya pasó. Elegí un turno posterior.")
        max_date = today_local + timedelta(days=venue.max_advance_days)
        if booking_date > max_date:
            raise BookingError(
                f"Solo se permiten reservas hasta con {venue.max_advance_days} días de anticipación."
            )

    op_hours = get_operating_hours(venue, booking_date)
    if not op_hours or op_hours.is_closed:
        raise BookingError("El complejo permanece cerrado en la fecha seleccionada.")

    valid_slots = generate_time_slots(
        op_hours.open_time,
        op_hours.close_time,
        court.sport.slot_duration_minutes,
    )
    matched_slot = next((slot for slot in valid_slots if slot[0] == start_time), None)
    if not matched_slot:
        raise BookingError(
            "El horario seleccionado no corresponde a una franja válida para este deporte."
        )
    end_time = matched_slot[1]

    try:
        with transaction.atomic():
            locked_court = Court.objects.select_for_update().select_related(
                "venue", "sport"
            ).get(pk=court.pk)

            overlapping_booking = Booking.objects.filter(
                court=locked_court,
                date=booking_date,
                status__in=Booking.ACTIVE_STATUSES,
                start_time__lt=end_time,
                end_time__gt=start_time,
            ).exists()
            if overlapping_booking:
                raise BookingError(
                    "Lo sentimos, esa cancha y horario acaban de ser reservados."
                )

            overlapping_block = CourtBlock.objects.filter(
                court=locked_court,
                date=booking_date,
                start_time__lt=end_time,
                end_time__gt=start_time,
            ).exists()
            if overlapping_block:
                raise BookingError(
                    "La cancha se encuentra bloqueada en esa franja horaria."
                )

            booking = Booking.objects.create(
                venue=locked_court.venue,
                court=locked_court,
                date=booking_date,
                start_time=start_time,
                end_time=end_time,
                customer_name=customer_name,
                customer_phone=customer_phone,
                customer_email=customer_email,
                status=Booking.Status.CONFIRMED,
                source=source,
                price_snapshot=locked_court.price,
                notes=notes,
                created_by=created_by,
            )
    except IntegrityError:
        raise BookingError("Lo sentimos, esa cancha y horario ya están ocupados.")

    if send_notifications:
        notify_booking_confirmed(booking)

    return booking


def can_customer_cancel(booking: Booking) -> tuple[bool, str]:
    """Verifica si el cliente todavía está dentro del plazo permitido para cancelar."""
    if booking.status != Booking.Status.CONFIRMED:
        return False, "Solo se pueden cancelar reservas confirmadas."

    start_naive = datetime.combine(booking.date, booking.start_time)
    start_aware = timezone.make_aware(start_naive, timezone.get_current_timezone())
    now = timezone.localtime()
    min_hours = booking.venue.min_cancel_hours
    cutoff = start_aware - timedelta(hours=min_hours)

    if now > cutoff:
        return (
            False,
            f"Las cancelaciones online se permiten hasta {min_hours} hs antes del turno. "
            "Contactá al complejo por WhatsApp.",
        )
    return True, ""


def cancel_booking(
    booking: Booking,
    *,
    by_staff: bool = False,
    send_notifications: bool = True,
) -> Booking:
    if booking.status == Booking.Status.CANCELLED:
        raise BookingError("Esta reserva ya fue cancelada.")

    if not by_staff:
        allowed, reason = can_customer_cancel(booking)
        if not allowed:
            raise BookingError(reason)

    booking.status = Booking.Status.CANCELLED
    booking.cancelled_at = timezone.now()
    booking.save(update_fields=["status", "cancelled_at", "updated_at"])

    if send_notifications:
        notify_booking_cancelled(booking)

    return booking


def update_booking_status(booking: Booking, new_status: str) -> Booking:
    valid_statuses = {choice[0] for choice in Booking.Status.choices}
    if new_status not in valid_statuses:
        raise BookingError("Estado de reserva inválido.")

    if new_status == Booking.Status.CANCELLED:
        return cancel_booking(booking, by_staff=True)

    booking.status = new_status
    booking.save(update_fields=["status", "updated_at"])
    return booking
