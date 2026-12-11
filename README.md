# Sistema de Gestión de Reservas de Canchas (Demo)

Sistema web estandarizado para complejos deportivos (Fútbol, Pádel y cualquier otro deporte configurable) construido con **Python + Django**, **PostgreSQL (Supabase)**, **Resend** y **Twilio WhatsApp**.

## Características principales

- **Portal público sin registro**: el cliente elige deporte → fecha/horario/cancha → carga datos mínimos (Nombre, WhatsApp y Email opcional) → confirmación automática y comprobante con link de cancelación.
- **Duración configurable por deporte**: por ejemplo, Fútbol 5 (60 min) y Pádel (90 min), extensible desde el panel.
- **Protección contra doble reserva**: bloqueo transaccional + restricción única en PostgreSQL/SQLite.
- **Panel Operativo (`/panel/`)**: grilla diaria de turnos por cancha, carga manual rápida en mostrador, cambio de estado (Completada, No se presentó, Cancelada) y bloqueos por lluvia/mantenimiento.
- **Panel de Administración (`/panel/admin/`)**: métricas básicas, ABM de deportes, canchas/tarifas, horarios de atención, operadores y **Centro de Notificaciones + Simulador de Bot WhatsApp** para demostraciones.
- **Integraciones listas por `.env`**:
  - **Supabase (PostgreSQL)** con fallback automático a `db.sqlite3` local.
  - **Resend** para comprobantes por email (modo simulado automático si falta `RESEND_API_KEY`).
  - **Twilio WhatsApp** para confirmaciones y webhook bot (`POST /webhooks/twilio/whatsapp/`).

---

## Levantar con Docker (PC de escritorio o portátil)

1. Copiá el archivo de variables de entorno:
   ```powershell
   Copy-Item .env.example .env
   ```
2. *(Opcional)* Editá `.env` para pegar tu `DATABASE_URL` de **Supabase** (Session o Transaction Pooler), `RESEND_API_KEY` y credenciales de **Twilio**. Si dejás `DATABASE_URL` vacío, usa `db.sqlite3` local.
3. Levantá el contenedor y cargá los datos de demostración:
   ```powershell
   docker compose up --build -d
   docker compose exec web python manage.py seed_demo
   ```
4. Abrí en el navegador:
   - **Portal clientes**: `http://localhost:8001/`
   - **Panel personal**: `http://localhost:8001/cuenta/ingresar/`
   - **Django Admin (Soporte)**: `http://localhost:8001/django-admin/`

---

## Usuarios de prueba (`seed_demo`)

| Rol | Usuario | Contraseña | Acceso |
| :--- | :--- | :--- | :--- |
| **Soporte / Superadmin** | `soporte` | `soporte123` | Acceso total + `/django-admin/` |
| **Administrador (Dueño)** | `admin` | `admin123` | Agenda + Panel `/panel/admin/` (métricas, deportes, canchas, horarios, operadores, bot demo) |
| **Operador (Empleado)** | `operador` | `operador123` | Agenda diaria, reservas y bloqueos (`/panel/`) |

---

## Guión rápido para mostrar la demo en el local

1. **Bot de WhatsApp**: ingresar como `admin` → *Administración → Notificaciones y Bot Demo* y simular un cliente escribiendo *"Hola, quiero reservar pádel"*. Mostrar la respuesta automática con el link directo.
2. **Reserva del cliente**: abrir `/` (incluso en vista móvil desde DevTools), elegir **Pádel** o **Fútbol 5**, elegir horario libre, completar Nombre + WhatsApp y confirmar. Mostrar el comprobante instantáneo.
3. **Notificaciones**: volver a *Notificaciones y Bot Demo* para mostrar el mensaje de WhatsApp y el email de comprobante registrados automáticamente.
4. **Agenda del Operador**: ingresar como `operador`, mostrar el turno recién cargado en la grilla del día, cargar un turno manual presencial y cambiar estado o cancelar para ver cómo se libera la cancha al instante.

---

## Tests automatizados

Los tests usan una base SQLite en memoria automáticamente (no modifican tus datos de Supabase):

```powershell
.\.venv\Scripts\python.exe manage.py test
```
