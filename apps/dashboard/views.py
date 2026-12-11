from datetime import date, datetime, timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import operator_required, venue_admin_required
from apps.bookings.models import Booking
from apps.bookings.services import (
    BookingError,
    create_booking,
    get_active_venue,
    get_sport_availability_grid,
    update_booking_status,
)
from apps.dashboard.forms import (
    CourtBlockForm,
    CourtForm,
    OperatorCreateForm,
    SportForm,
    StaffBookingForm,
    VenueSettingsForm,
)
from apps.notifications.models import NotificationLog
from apps.notifications.services import build_bot_reply_text
from apps.venues.models import Court, CourtBlock, OperatingHours, Sport

User = get_user_model()


def _get_user_venue(user):
    if getattr(user, "venue", None):
        return user.venue
    return get_active_venue()


def _parse_date(raw: str | None, fallback: date) -> date:
    if not raw:
        return fallback
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return fallback


# ============================================================
# PANEL OPERATIVO (Operadores y Administradores)
# ============================================================


@operator_required
def agenda_view(request):
    venue = _get_user_venue(request.user)
    if not venue:
        return render(request, "bookings/no_venue.html")

    today = timezone.localdate()
    selected_date = _parse_date(request.GET.get("date"), today)
    sports = list(
        Sport.objects.filter(venue=venue, is_active=True).order_by("display_order", "name")
    )
    selected_sport_slug = request.GET.get("sport")
    selected_sport = next(
        (s for s in sports if s.slug == selected_sport_slug),
        sports[0] if sports else None,
    )

    grid = (
        get_sport_availability_grid(selected_sport, selected_date, include_past=True)
        if selected_sport
        else None
    )

    day_bookings = Booking.objects.filter(venue=venue, date=selected_date)
    day_summary = {
        "total_active": day_bookings.filter(status__in=Booking.ACTIVE_STATUSES).count(),
        "completed": day_bookings.filter(status=Booking.Status.COMPLETED).count(),
        "cancelled": day_bookings.filter(status=Booking.Status.CANCELLED).count(),
        "estimated_revenue": day_bookings.filter(status__in=Booking.ACTIVE_STATUSES).aggregate(
            total=Sum("price_snapshot")
        )["total"]
        or 0,
    }

    return render(
        request,
        "dashboard/agenda.html",
        {
            "venue": venue,
            "sports": sports,
            "selected_sport": selected_sport,
            "selected_date": selected_date,
            "prev_date": selected_date - timedelta(days=1),
            "next_date": selected_date + timedelta(days=1),
            "today": today,
            "grid": grid,
            "day_summary": day_summary,
            "staff_booking_form": StaffBookingForm(),
        },
    )


@operator_required
@require_POST
def create_staff_booking(request):
    venue = _get_user_venue(request.user)
    form = StaffBookingForm(request.POST)
    next_url = request.POST.get("next") or "dashboard:agenda"

    if form.is_valid():
        court = get_object_or_404(Court, pk=form.cleaned_data["court_id"], venue=venue)
        try:
            booking = create_booking(
                court=court,
                booking_date=form.cleaned_data["date"],
                start_time=form.cleaned_data["start_time"],
                customer_name=form.cleaned_data["customer_name"],
                customer_phone=form.cleaned_data["customer_phone"],
                customer_email=form.cleaned_data["customer_email"],
                source=form.cleaned_data["source"],
                notes=form.cleaned_data["notes"],
                created_by=request.user,
                by_staff=True,
            )
            messages.success(
                request,
                f"Reserva {booking.code} agendada y aprobada automáticamente para {booking.customer_name}.",
            )
        except BookingError as exc:
            messages.error(request, str(exc))
    else:
        messages.error(request, "Revisá los datos del formulario de reserva.")

    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("dashboard:agenda")


@operator_required
@require_POST
def change_booking_status(request, booking_id: int):
    venue = _get_user_venue(request.user)
    booking = get_object_or_404(Booking, pk=booking_id, venue=venue)
    new_status = request.POST.get("status", "")
    next_url = request.POST.get("next", "")

    try:
        update_booking_status(booking, new_status)
        messages.success(
            request,
            f"Reserva {booking.code} actualizada a '{booking.get_status_display()}'.",
        )
    except BookingError as exc:
        messages.error(request, str(exc))

    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("dashboard:agenda")


@operator_required
def bookings_list_view(request):
    venue = _get_user_venue(request.user)
    if not venue:
        return render(request, "bookings/no_venue.html")

    query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()
    date_filter = request.GET.get("date", "").strip()

    bookings = Booking.objects.filter(venue=venue).select_related(
        "court", "court__sport", "created_by"
    )
    if query:
        bookings = bookings.filter(
            Q(code__icontains=query)
            | Q(customer_name__icontains=query)
            | Q(customer_phone__icontains=query)
            | Q(customer_email__icontains=query)
        )
    if status_filter:
        bookings = bookings.filter(status=status_filter)
    if date_filter:
        parsed = _parse_date(date_filter, None)
        if parsed:
            bookings = bookings.filter(date=parsed)

    bookings = bookings.order_by("-date", "-start_time")[:100]

    return render(
        request,
        "dashboard/bookings_list.html",
        {
            "venue": venue,
            "bookings": bookings,
            "query": query,
            "status_filter": status_filter,
            "date_filter": date_filter,
            "status_choices": Booking.Status.choices,
        },
    )


@operator_required
def blocks_list_view(request):
    venue = _get_user_venue(request.user)
    if not venue:
        return render(request, "bookings/no_venue.html")

    if request.method == "POST":
        form = CourtBlockForm(request.POST, venue=venue)
        if form.is_valid():
            block = form.save(commit=False)
            block.created_by = request.user
            block.save()
            messages.success(request, f"Bloqueo registrado en {block.court.name}.")
            return redirect("dashboard:blocks_list")
    else:
        form = CourtBlockForm(venue=venue, initial={"date": timezone.localdate()})

    blocks = (
        CourtBlock.objects.filter(court__venue=venue)
        .select_related("court", "court__sport", "created_by")
        .order_by("-date", "start_time")[:50]
    )
    return render(
        request,
        "dashboard/blocks_list.html",
        {
            "venue": venue,
            "form": form,
            "blocks": blocks,
        },
    )


@operator_required
@require_POST
def delete_block(request, block_id: int):
    venue = _get_user_venue(request.user)
    block = get_object_or_404(CourtBlock, pk=block_id, court__venue=venue)
    block.delete()
    messages.success(request, "Bloqueo eliminado. El horario volvió a quedar disponible.")
    return redirect("dashboard:blocks_list")


# ============================================================
# PANEL DE ADMINISTRACIÓN (Solo Administradores / Dueños)
# ============================================================


@venue_admin_required
def admin_overview(request):
    venue = _get_user_venue(request.user)
    if not venue:
        return render(request, "bookings/no_venue.html")

    today = timezone.localdate()
    week_end = today + timedelta(days=7)
    month_start = today.replace(day=1)

    all_bookings = Booking.objects.filter(venue=venue)
    today_active = all_bookings.filter(date=today, status__in=Booking.ACTIVE_STATUSES)
    next_7_active = all_bookings.filter(
        date__gte=today, date__lt=week_end, status__in=Booking.ACTIVE_STATUSES
    )
    month_active = all_bookings.filter(date__gte=month_start, status__in=Booking.ACTIVE_STATUSES)
    month_cancelled = all_bookings.filter(date__gte=month_start, status=Booking.Status.CANCELLED)

    sport_stats = (
        Sport.objects.filter(venue=venue)
        .annotate(
            courts_count=Count("courts", filter=Q(courts__is_active=True), distinct=True),
            month_bookings=Count(
                "courts__bookings",
                filter=Q(
                    courts__bookings__date__gte=month_start,
                    courts__bookings__status__in=Booking.ACTIVE_STATUSES,
                ),
                distinct=True,
            ),
            month_revenue=Sum(
                "courts__bookings__price_snapshot",
                filter=Q(
                    courts__bookings__date__gte=month_start,
                    courts__bookings__status__in=Booking.ACTIVE_STATUSES,
                ),
            ),
        )
        .order_by("display_order", "name")
    )

    metrics = {
        "today_count": today_active.count(),
        "next_7_count": next_7_active.count(),
        "month_revenue": month_active.aggregate(total=Sum("price_snapshot"))["total"] or 0,
        "month_cancelled": month_cancelled.count(),
        "active_courts": Court.objects.filter(venue=venue, is_active=True).count(),
        "active_operators": User.objects.filter(
            venue=venue, role=User.Role.OPERATOR, is_active=True
        ).count(),
    }

    return render(
        request,
        "dashboard/admin_overview.html",
        {
            "venue": venue,
            "metrics": metrics,
            "sport_stats": sport_stats,
        },
    )


@venue_admin_required
def sports_manage(request):
    venue = _get_user_venue(request.user)
    if request.method == "POST":
        sport_id = request.POST.get("sport_id")
        instance = get_object_or_404(Sport, pk=sport_id, venue=venue) if sport_id else None
        form = SportForm(request.POST, instance=instance)
        if form.is_valid():
            sport = form.save(commit=False)
            sport.venue = venue
            sport.save()
            messages.success(request, f"Deporte '{sport.name}' guardado correctamente.")
            return redirect("dashboard:sports_manage")
    else:
        form = SportForm()

    sports = Sport.objects.filter(venue=venue).annotate(
        courts_count=Count("courts")
    ).order_by("display_order", "name")
    return render(
        request,
        "dashboard/sports_manage.html",
        {
            "venue": venue,
            "sports": sports,
            "form": form,
        },
    )


@venue_admin_required
def courts_manage(request):
    venue = _get_user_venue(request.user)
    if request.method == "POST":
        court_id = request.POST.get("court_id")
        instance = get_object_or_404(Court, pk=court_id, venue=venue) if court_id else None
        form = CourtForm(request.POST, instance=instance, venue=venue)
        if form.is_valid():
            court = form.save(commit=False)
            court.venue = venue
            court.save()
            messages.success(request, f"Cancha '{court.name}' guardada correctamente.")
            return redirect("dashboard:courts_manage")
    else:
        form = CourtForm(venue=venue)

    courts = Court.objects.filter(venue=venue).select_related("sport").order_by(
        "sport__display_order", "display_order", "name"
    )
    return render(
        request,
        "dashboard/courts_manage.html",
        {
            "venue": venue,
            "courts": courts,
            "form": form,
        },
    )


@venue_admin_required
def venue_settings_view(request):
    venue = _get_user_venue(request.user)
    hours_list = list(OperatingHours.objects.filter(venue=venue).order_by("day_of_week"))

    if request.method == "POST":
        action = request.POST.get("action", "venue")
        if action == "hours":
            for oh in hours_list:
                is_closed = request.POST.get(f"closed_{oh.day_of_week}") == "on"
                raw_open = request.POST.get(f"open_{oh.day_of_week}")
                raw_close = request.POST.get(f"close_{oh.day_of_week}")
                oh.is_closed = is_closed
                if raw_open:
                    oh.open_time = datetime.strptime(raw_open, "%H:%M").time()
                if raw_close:
                    oh.close_time = datetime.strptime(raw_close, "%H:%M").time()
                if not oh.is_closed and oh.close_time <= oh.open_time:
                    messages.error(
                        request,
                        f"En {oh.get_day_of_week_display()} la hora de cierre debe ser mayor a la apertura.",
                    )
                    return redirect("dashboard:venue_settings")
                oh.save()
            messages.success(request, "Horarios de atención actualizados.")
            return redirect("dashboard:venue_settings")
        else:
            form = VenueSettingsForm(request.POST, instance=venue)
            if form.is_valid():
                form.save()
                messages.success(request, "Configuración del complejo guardada.")
                return redirect("dashboard:venue_settings")
    else:
        form = VenueSettingsForm(instance=venue)

    return render(
        request,
        "dashboard/venue_settings.html",
        {
            "venue": venue,
            "form": form,
            "hours_list": hours_list,
        },
    )


@venue_admin_required
def operators_manage(request):
    venue = _get_user_venue(request.user)
    if request.method == "POST":
        action = request.POST.get("action", "create")
        if action == "toggle":
            target_id = request.POST.get("user_id")
            target = get_object_or_404(User, pk=target_id, venue=venue)
            if target.pk == request.user.pk:
                messages.error(request, "No podés desactivar tu propia cuenta.")
            else:
                target.is_active = not target.is_active
                target.save(update_fields=["is_active"])
                messages.success(
                    request,
                    f"Usuario '{target.username}' {'activado' if target.is_active else 'desactivado'}.",
                )
            return redirect("dashboard:operators_manage")

        form = OperatorCreateForm(request.POST)
        if form.is_valid():
            user = User.objects.create_user(
                username=form.cleaned_data["username"],
                password=form.cleaned_data["password"],
                first_name=form.cleaned_data["first_name"],
                last_name=form.cleaned_data["last_name"],
                phone=form.cleaned_data["phone"],
                role=form.cleaned_data["role"],
                venue=venue,
            )
            messages.success(
                request,
                f"Usuario '{user.username}' ({user.get_role_display()}) creado.",
            )
            return redirect("dashboard:operators_manage")
    else:
        form = OperatorCreateForm()

    staff = User.objects.filter(venue=venue).exclude(is_superuser=True).order_by("role", "username")
    return render(
        request,
        "dashboard/operators_manage.html",
        {
            "venue": venue,
            "staff": staff,
            "form": form,
        },
    )


@venue_admin_required
def notifications_center(request):
    venue = _get_user_venue(request.user)
    sim_incoming = ""
    sim_reply = ""

    if request.method == "POST" and request.POST.get("action") == "simulate_bot":
        sim_incoming = request.POST.get("message", "Hola! Quiero reservar una cancha").strip()
        sim_sender = request.POST.get("sender", "+54 9 11 5555-9876").strip()
        sim_reply = build_bot_reply_text(venue, sender=sim_sender, incoming_text=sim_incoming)

    logs = NotificationLog.objects.select_related("booking").order_by("-created_at")[:50]
    return render(
        request,
        "dashboard/notifications_center.html",
        {
            "venue": venue,
            "logs": logs,
            "sim_incoming": sim_incoming,
            "sim_reply": sim_reply,
        },
    )
