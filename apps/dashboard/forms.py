from django import forms
from django.contrib.auth import get_user_model

from apps.bookings.models import Booking
from apps.venues.models import Court, CourtBlock, Sport, Venue

User = get_user_model()


class StaffBookingForm(forms.Form):
    court_id = forms.IntegerField(widget=forms.HiddenInput())
    date = forms.DateField(widget=forms.HiddenInput())
    start_time = forms.TimeField(widget=forms.HiddenInput(), input_formats=["%H:%M", "%H:%M:%S"])
    customer_name = forms.CharField(
        label="Nombre del cliente",
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Ej: Lucas Díaz"}),
    )
    customer_phone = forms.CharField(
        label="WhatsApp / Teléfono",
        max_length=30,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "+54 9 11 ..."}),
    )
    customer_email = forms.EmailField(
        label="Email (opcional)",
        required=False,
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "cliente@mail.com"}),
    )
    source = forms.ChoiceField(
        label="Origen",
        choices=Booking.Source.choices,
        initial=Booking.Source.LOCAL,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    notes = forms.CharField(
        label="Observaciones",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )


class CourtBlockForm(forms.ModelForm):
    class Meta:
        model = CourtBlock
        fields = ["court", "date", "start_time", "end_time", "reason"]
        widgets = {
            "court": forms.Select(attrs={"class": "form-select"}),
            "date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "start_time": forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
            "end_time": forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
            "reason": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Ej: Lluvia, mantenimiento, torneo"}
            ),
        }

    def __init__(self, *args, venue=None, **kwargs):
        super().__init__(*args, **kwargs)
        if venue is not None:
            self.fields["court"].queryset = Court.objects.filter(
                venue=venue, is_active=True
            ).select_related("sport")


class SportForm(forms.ModelForm):
    class Meta:
        model = Sport
        fields = ["name", "slot_duration_minutes", "description", "icon", "display_order", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Ej: Tenis, Vóley, Fútbol 7"}),
            "slot_duration_minutes": forms.NumberInput(
                attrs={"class": "form-control", "min": 30, "max": 240, "step": 15}
            ),
            "description": forms.TextInput(attrs={"class": "form-control"}),
            "icon": forms.TextInput(attrs={"class": "form-control", "placeholder": "bi-trophy"}),
            "display_order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class CourtForm(forms.ModelForm):
    class Meta:
        model = Court
        fields = [
            "sport",
            "name",
            "price",
            "surface",
            "is_indoor",
            "has_lighting",
            "display_order",
            "is_active",
        ]
        widgets = {
            "sport": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Ej: Cancha 4 Techada"}),
            "price": forms.NumberInput(attrs={"class": "form-control", "min": 0, "step": "500"}),
            "surface": forms.TextInput(attrs={"class": "form-control", "placeholder": "Césped / Blindex / Polvo"}),
            "is_indoor": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "has_lighting": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "display_order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, venue=None, **kwargs):
        super().__init__(*args, **kwargs)
        if venue is not None:
            self.fields["sport"].queryset = Sport.objects.filter(venue=venue).order_by(
                "display_order", "name"
            )


class VenueSettingsForm(forms.ModelForm):
    class Meta:
        model = Venue
        fields = [
            "name",
            "address",
            "whatsapp_number",
            "currency_symbol",
            "welcome_message",
            "min_cancel_hours",
            "max_advance_days",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "address": forms.TextInput(attrs={"class": "form-control"}),
            "whatsapp_number": forms.TextInput(attrs={"class": "form-control"}),
            "currency_symbol": forms.TextInput(attrs={"class": "form-control"}),
            "welcome_message": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "min_cancel_hours": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "max_advance_days": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
        }


class OperatorCreateForm(forms.Form):
    username = forms.CharField(
        label="Usuario",
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "ej: operador2"}),
    )
    first_name = forms.CharField(
        label="Nombre",
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    last_name = forms.CharField(
        label="Apellido",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    phone = forms.CharField(
        label="Teléfono",
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    role = forms.ChoiceField(
        label="Rol",
        choices=[
            (User.Role.OPERATOR, "Operador (gestión diaria)"),
            (User.Role.ADMIN, "Administrador (dueño)"),
        ],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    password = forms.CharField(
        label="Contraseña inicial",
        min_length=6,
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("Ya existe un usuario con ese nombre.")
        return username
