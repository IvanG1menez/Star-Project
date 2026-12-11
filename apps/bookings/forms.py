from django import forms


class PublicBookingForm(forms.Form):
    customer_name = forms.CharField(
        label="Tu nombre o apodo",
        max_length=120,
        widget=forms.TextInput(
            attrs={
                "class": "form-control form-control-lg",
                "placeholder": "Ej: Martín Gómez",
                "autocomplete": "name",
            }
        ),
    )
    customer_phone = forms.CharField(
        label="WhatsApp",
        max_length=30,
        help_text="Te enviaremos la confirmación y el código de reserva por WhatsApp.",
        widget=forms.TextInput(
            attrs={
                "class": "form-control form-control-lg",
                "placeholder": "Ej: +54 9 11 5555-1234",
                "autocomplete": "tel",
            }
        ),
    )
    customer_email = forms.EmailField(
        label="Email (opcional)",
        required=False,
        help_text="Si lo completás, también te mandamos el comprobante por correo.",
        widget=forms.EmailInput(
            attrs={
                "class": "form-control",
                "placeholder": "tuemail@ejemplo.com",
                "autocomplete": "email",
            }
        ),
    )
    notes = forms.CharField(
        label="Comentario adicional (opcional)",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 2,
                "placeholder": "Ej: Necesitamos alquiler de paletas / pecheras",
            }
        ),
    )
