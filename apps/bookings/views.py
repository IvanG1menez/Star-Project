from datetime import date, datetime, timedelta

from django.contrib import messages
from django.db.models import Count, Min, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.bookings.forms import PublicBookingForm
from apps.bookings.models import Booking
from apps.bookings.services import (
    BookingError,
    can_customer_cancel,
    cancel_booking,
    create_booking,
    get_active_venue,
    get_operating_hours,
    get_sport_availability_grid,
)
from apps.venues.models import Court, Sport


def _parse_date_param(raw: str | None, default_date: date) -> date:
    if not raw:
        return default_date
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return default_date


def home(request):
    venue = get_active_venue()
    if not venue:
        return render(request, "bookings/no_venue.html")

    sports = (
        Sport.objects.filter(venue=venue, is_active=True)
        .annotate(
            active_courts_count=Count("courts", filter=Q(courts__is_active=True)),
            min_price=Min("courts__price", filter=Q(courts__is_active=True)),
        )
        .order_by("display_order", "name")
    )
    today = timezone.localdate()
    today_hours = get_operating_hours(venue, today)

    return render(
        request,
        "bookings/home.html",
        {
            "venue": venue,
            "sports": sports,
            "today_hours": today_hours,
        },
    )


def sport_schedule(request, sport_slug: str):
    venue = get_active_venue()
    if not venue:
        return render(request, "bookings/no_venue.html")

    sport = get_object_or_404(Sport, venue=venue, slug=sport_slug, is_active=True)
    today = timezone.localdate()
    max_date = today + timedelta(days=venue.max_advance_days)

    selected_date = _parse_date_param(request.GET.get("date"), today)
    if selected_date < today:
        selected_date = today
    elif selected_date > max_date:
        selected_date = max_date

    grid = get_sport_availability_grid(sport, selected_date, include_past=False)

    quick_dates = [today + timedelta(days=i) for i in range(min(7, venue.max_advance_days + 1))]
    other_sports = Sport.objects.filter(venue=venue, is_active=True).order_by(
        "display_order", "name"
    )

    context = {
        "venue": venue,
        "sport": sport,
        "other_sports": other_sports,
        "selected_date": selected_date,
        "today": today,
        "max_date": max_date,
        "quick_dates": quick_dates,
        "grid": grid,
    }

    if request.headers.get("HX-Request") == "true":
        return render(request, "bookings/partials/slots_grid.html", context)

    return render(request, "bookings/sport_schedule.html", context)


def confirm_booking(request, sport_slug: str):
    venue = get_active_venue()
    if not venue:
        return render(request, "bookings/no_venue.html")

    sport = get_object_or_404(Sport, venue=venue, slug=sport_slug, is_active=True)
    court_id = request.GET.get("court") or request.POST.get("court")
    raw_date = request.GET.get("date") or request.POST.get("date")
    raw_time = request.GET.get("time") or request.POST.get("time")

    court = get_object_or_404(Court, pk=court_id, venue=venue, sport=sport, is_active=True)
    try:
        booking_date = date.fromisoformat(raw_date)
        start_time = datetime.strptime(raw_time, "%H:%M").time()
    except (TypeError, ValueError):
        messages.error(request, "Seleccioná una fecha y horario válidos para reservar.")
        return redirect("bookings:sport_schedule", sport_slug=sport.slug)

    end_dt = datetime.combine(booking_date, start_time) + timedelta(
        minutes=sport.slot_duration_minutes
    )
    end_time = end_dt.time()

    if request.method == "POST":
        form = PublicBookingForm(request.POST)
        if form.is_valid():
            try:
                booking = create_booking(
                    court=court,
                    booking_date=booking_date,
                    start_time=start_time,
                    customer_name=form.cleaned_data["customer_name"],
                    customer_phone=form.cleaned_data["customer_phone"],
                    customer_email=form.cleaned_data["customer_email"],
                    notes=form.cleaned_data["notes"],
                    source=Booking.Source.WEB,
                    by_staff=False,
                )
                messages.success(
                    request,
                    f"¡Reserva {booking.code} confirmada automáticamente!",
                )
                return redirect("bookings:detail", token=booking.cancel_token)
            except BookingError as exc:
                messages.error(request, str(exc))
    else:
        form = PublicBookingForm()

    return render(
        request,
        "bookings/confirm_booking.html",
        {
            "venue": venue,
            "sport": sport,
            "court": court,
            "booking_date": booking_date,
            "start_time": start_time,
            "end_time": end_time,
            "form": form,
        },
    )


def booking_detail(request, token):
    booking = get_object_or_404(
        Booking.objects.select_related("venue", "court", "court__sport"),
        cancel_token=token,
    )
    can_cancel, cancel_reason = can_customer_cancel(booking)
    return render(
        request,
        "bookings/booking_detail.html",
        {
            "venue": booking.venue,
            "booking": booking,
            "can_cancel": can_cancel,
            "cancel_reason": cancel_reason,
        },
    )


@require_POST
def booking_cancel_public(request, token):
    booking = get_object_or_404(
        Booking.objects.select_related("venue", "court", "court__sport"),
        cancel_token=token,
    )
    try:
        cancel_booking(booking, by_staff=False)
        messages.success(
            request,
            f"Tu reserva {booking.code} fue cancelada y el horario quedó liberado.",
        )
    except BookingError as exc:
        messages.error(request, str(exc))
    return redirect("bookings:detail", token=booking.cancel_token)
