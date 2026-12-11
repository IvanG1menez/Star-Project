from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def operator_required(view_func):
    """Permite acceso a Operadores, Administradores y Superadmin."""

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_operator_or_above:
            raise PermissionDenied("No tenés permisos para acceder al panel operativo.")
        return view_func(request, *args, **kwargs)

    return _wrapped


def venue_admin_required(view_func):
    """Permite acceso solo a Administradores del complejo y Superadmin."""

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_venue_admin:
            raise PermissionDenied("Esta sección es exclusiva para Administradores.")
        return view_func(request, *args, **kwargs)

    return _wrapped
