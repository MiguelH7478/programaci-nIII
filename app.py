"""Sistema de Barbería: panel, agenda, catálogos y reportes."""
from __future__ import annotations

import io
import os
import re
import secrets
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import Flask, Response, abort, flash, jsonify, redirect, render_template, request, send_from_directory, session, url_for
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from db import Base, SessionLocal, engine
from models import AppMeta, Appointment, Barber, Client, Service

app = Flask(__name__)
from werkzeug.middleware.proxy_fix import ProxyFix
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax").strip()
if COOKIE_SAMESITE not in {"Lax", "Strict", "None"}:
    COOKIE_SAMESITE = "Lax"
COOKIE_SECURE = os.getenv(
    "SESSION_COOKIE_SECURE",
    "true" if COOKIE_SAMESITE == "None" else "false",
).strip().lower() in {"1", "true", "yes", "on"}
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE=COOKIE_SAMESITE,
    SESSION_COOKIE_SECURE=COOKIE_SECURE,
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,
)


@app.after_request
def apply_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
        "script-src 'self'; connect-src 'self' https://fonts.gstatic.com; "
        "style-src 'self' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; form-action 'self'",
    )
    if request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


try:
    BUSINESS_TZ = ZoneInfo(os.getenv("BARBERIA_TIMEZONE", "America/Chicago"))
except ZoneInfoNotFoundError:
    BUSINESS_TZ = ZoneInfo("UTC")
    app.logger.warning("Zona horaria no válida; se utilizará UTC")

STATUSES = {
    "confirmada": "Confirmada",
    "en_curso": "En curso",
    "completada": "Completada",
    "cancelada": "Cancelada",
    "no_asistio": "No asistió",
}
ACTIVE_APPOINTMENT_STATUSES = ("confirmada", "en_curso")
SEED_KEY = "demo_seed_v1"
BOOKING_SLOT_MIN = 15
DEFAULT_BUSINESS_HOURS = {
    0: ("09:00", "18:00"),  # lunes
    1: ("09:00", "18:00"),
    2: ("09:00", "18:00"),
    3: ("09:00", "18:00"),
    4: ("09:00", "18:00"),
    5: ("09:00", "16:00"),  # sábado
    6: None,  # domingo cerrado
}


def business_now() -> datetime:
    return datetime.now(BUSINESS_TZ).replace(tzinfo=None, second=0, microsecond=0)


def _seed_demo_data(db) -> None:
    """Siembra ejemplos solo una vez y solo sobre una base de negocio vacía."""
    if db.get(AppMeta, SEED_KEY):
        return
    db.add(AppMeta(key=SEED_KEY, value="1"))
    # El INSERT único hace que dos arranques simultáneos no dupliquen la muestra.
    db.flush()
    counts = [db.scalar(select(func.count()).select_from(model)) or 0 for model in (Client, Barber, Service, Appointment)]
    if any(counts):
        return

    barbers = [
        Barber(name="Mateo Ríos", phone="+503 7001 1020", specialty="Corte clásico y tijera"),
        Barber(name="Diego Luna", phone="+503 7001 2030", specialty="Degradados y diseño"),
        Barber(name="Iván Cruz", phone="+503 7001 3040", specialty="Barba y afeitado"),
    ]
    services = [
        Service(name="Corte clásico", description="Corte a tijera o máquina", duration_min=45, price=Decimal("5.50")),
        Service(name="Corte + barba", description="Corte completo y perfilado de barba", duration_min=70, price=Decimal("7.00")),
        Service(name="Afeitado tradicional", description="Toalla caliente y navaja", duration_min=35, price=Decimal("5.00")),
        Service(name="Degradado", description="Fade y acabado a detalle", duration_min=50, price=Decimal("6.50")),
    ]
    clients = [
        Client(name="Santiago Torres", phone="+503 7000 5678", email="santiago@example.com", notes="Prefiere tijera en la parte superior"),
        Client(name="Emiliano Vega", phone="+503 7001 6789", email="emiliano@example.com"),
        Client(name="Nicolás Flores", phone="+503 7002 7890", email="nicolas@example.com"),
        Client(name="Andrés Salas", phone="+503 7003 8901", email="andres@example.com"),
    ]
    db.add_all(barbers + services + clients)
    db.flush()

    today = business_now().date()
    start = business_now().replace(minute=0) + timedelta(hours=1)
    demo_appointments = [
        Appointment(client=clients[0], barber=barbers[0], service=services[0], starts_at=datetime.combine(today - timedelta(days=1), time(11, 0)), duration_min=45, price=services[0].price, status="completada", notes="Muestra de cita completada"),
        Appointment(client=clients[1], barber=barbers[1], service=services[3], starts_at=start, duration_min=50, price=services[3].price, status="confirmada", notes="Muestra de cita por confirmar"),
        Appointment(client=clients[2], barber=barbers[2], service=services[2], starts_at=start + timedelta(minutes=30), duration_min=35, price=services[2].price, status="confirmada"),
        Appointment(client=clients[3], barber=barbers[0], service=services[1], starts_at=start + timedelta(hours=2), duration_min=70, price=services[1].price, status="confirmada"),
    ]
    db.add_all(demo_appointments)


def _sync_catalog_values(db) -> None:
    price_by_name = {
        "Corte clásico": Decimal("5.50"),
        "Corte + barba": Decimal("7.00"),
        "Afeitado tradicional": Decimal("5.00"),
        "Degradado": Decimal("6.50"),
    }
    for service in db.scalars(select(Service)).all():
        if service.name in price_by_name:
            service.price = price_by_name[service.name]

    phone_by_name = {
        "Mateo Ríos": "+503 7001 1020",
        "Diego Luna": "+503 7001 2030",
        "Iván Cruz": "+503 7001 3040",
    }
    for barber in db.scalars(select(Barber)).all():
        if barber.name in phone_by_name:
            barber.phone = phone_by_name[barber.name]

    client_phone_by_name = {
        "Santiago Torres": "+503 7000 5678",
        "Emiliano Vega": "+503 7001 6789",
        "Nicolás Flores": "+503 7002 7890",
        "Andrés Salas": "+503 7003 8901",
    }
    for client in db.scalars(select(Client)).all():
        if client.name in client_phone_by_name:
            client.phone = client_phone_by_name[client.name]


def initialize_database() -> None:
    Base.metadata.create_all(bind=engine)
    try:
        with SessionLocal.begin() as db:
            _seed_demo_data(db)
            _sync_catalog_values(db)
    except IntegrityError:
        # Otro worker insertó la clave de siembra única primero.
        app.logger.info("La siembra inicial fue completada por otro proceso")


initialize_database()


@app.context_processor
def inject_layout_context():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return {"csrf_token": token, "today": business_now().date(), "statuses": STATUSES}


@app.before_request
def protect_state_changes():
    if request.method == "POST":
        submitted = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not secrets.compare_digest(submitted, expected):
            abort(400, description="La sesión del formulario venció. Recarga la página e inténtalo de nuevo.")


def _parse_date(value: str | None, fallback: date) -> date:
    try:
        return date.fromisoformat(value or "")
    except (ValueError, TypeError):
        return fallback


def _money(value: Decimal | int | float | None) -> str:
    amount = Decimal(str(value or 0)).quantize(Decimal("0.01"))
    return f"${amount:,.2f}"


def _long_date_es(value: date) -> str:
    weekdays = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    months = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
    return f"{weekdays[value.weekday()]}, {value.day} de {months[value.month - 1]}"


app.jinja_env.filters["money"] = _money
app.jinja_env.filters["fecha_larga"] = _long_date_es


def _parse_price(raw: str | None) -> Decimal:
    try:
        value = Decimal((raw or "").strip()).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValueError("Escribe un precio válido.")
    if not value.is_finite() or value < 0 or value > Decimal("999999.99"):
        raise ValueError("El precio debe estar entre $0 y $999,999.99.")
    return value


def _parse_int(raw: str | None, label: str, minimum: int, maximum: int) -> int:
    try:
        value = int(raw or "")
    except (TypeError, ValueError):
        raise ValueError(f"{label}: escribe un número válido.")
    if not minimum <= value <= maximum:
        raise ValueError(f"{label}: debe estar entre {minimum} y {maximum}.")
    return value


def _parse_starts_at(raw: str | None, allow_past: bool = False) -> datetime:
    try:
        value = datetime.fromisoformat((raw or "").strip())
    except ValueError:
        raise ValueError("Selecciona una fecha y hora válidas.")
    if value.tzinfo is not None:
        value = value.astimezone(BUSINESS_TZ).replace(tzinfo=None)
    if not allow_past and value < business_now() - timedelta(minutes=5):
        raise ValueError("La hora de inicio no puede estar en el pasado.")
    return value.replace(second=0, microsecond=0)


def _valid_name(raw: str | None, label: str, maximum: int = 120) -> str:
    value = " ".join((raw or "").split())
    if not value:
        raise ValueError(f"Escribe {label.lower()}.")
    if len(value) > maximum:
        raise ValueError(f"{label} no puede superar {maximum} caracteres.")
    return value


def _get_reference_data(db, appointment: Appointment | None = None):
    clients = list(db.scalars(select(Client).where(Client.active.is_(True)).order_by(Client.name)).all())
    barbers = list(db.scalars(select(Barber).where(Barber.active.is_(True)).order_by(Barber.name)).all())
    services = list(db.scalars(select(Service).where(Service.active.is_(True)).order_by(Service.name)).all())
    if appointment:
        if appointment.client_id not in {item.id for item in clients}:
            current = db.get(Client, appointment.client_id)
            if current is not None:
                clients.append(current)
                clients.sort(key=lambda item: item.name.casefold())
        if appointment.barber_id not in {item.id for item in barbers}:
            current = db.get(Barber, appointment.barber_id)
            if current is not None:
                barbers.append(current)
                barbers.sort(key=lambda item: item.name.casefold())
        if appointment.service_id not in {item.id for item in services}:
            current = db.get(Service, appointment.service_id)
            if current is not None:
                services.append(current)
                services.sort(key=lambda item: item.name.casefold())
    return clients, barbers, services


def _overlaps(starts_at: datetime, duration_min: int, existing: Appointment) -> bool:
    ends_at = starts_at + timedelta(minutes=duration_min)
    existing_ends_at = existing.starts_at + timedelta(minutes=existing.duration_min)
    return existing.starts_at < ends_at and existing_ends_at > starts_at


def _has_overlap(db, barber_id: int, starts_at: datetime, duration_min: int, exclude_id: int | None = None) -> bool:
    ends_at = starts_at + timedelta(minutes=duration_min)
    # El máximo permitido es 8 horas; se incluyen citas previas que pudieran cruzar medianoche.
    earliest = starts_at - timedelta(hours=8)
    query = select(Appointment).where(
        Appointment.barber_id == barber_id,
        Appointment.status != "cancelada",
        Appointment.starts_at >= earliest,
        Appointment.starts_at < ends_at,
    )
    if exclude_id is not None:
        query = query.where(Appointment.id != exclude_id)
    for existing in db.scalars(query).all():
        if _overlaps(starts_at, duration_min, existing):
            return True
    return False


def _business_hours_for(day: date):
    if os.getenv("BARBERIA_ALWAYS_OPEN", "").strip().lower() in {"1", "true", "yes", "on"}:
        return ("00:00", "23:59")
    return DEFAULT_BUSINESS_HOURS.get(day.weekday())


def _parse_time_hhmm(raw: str | None, label: str) -> time:
    try:
        return datetime.strptime((raw or "").strip(), "%H:%M").time()
    except ValueError:
        raise ValueError(f"{label}: hora no válida.")


def _within_business_hours(starts_at: datetime, duration_min: int) -> bool:
    hours = _business_hours_for(starts_at.date())
    if not hours:
        return False
    open_t = _parse_time_hhmm(hours[0], "Apertura")
    close_t = _parse_time_hhmm(hours[1], "Cierre")
    start_t = starts_at.time()
    end_dt = starts_at + timedelta(minutes=duration_min)
    if end_dt.date() != starts_at.date():
        return False
    return start_t >= open_t and end_dt.time() <= close_t and datetime.combine(starts_at.date(), open_t) <= starts_at


def _slot_label(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def _collect_day_appointments(db, day: date, barber_ids: list[int]) -> dict[int, list[Appointment]]:
    if not barber_ids:
        return {}
    start_at = datetime.combine(day, time.min)
    end_at = start_at + timedelta(days=1)
    rows = db.scalars(
        select(Appointment).where(
            Appointment.barber_id.in_(barber_ids),
            Appointment.status != "cancelada",
            Appointment.starts_at >= start_at - timedelta(hours=8),
            Appointment.starts_at < end_at,
        ).order_by(Appointment.starts_at)
    ).all()
    grouped: dict[int, list[Appointment]] = defaultdict(list)
    for row in rows:
        grouped[row.barber_id].append(row)
    return grouped


def _barber_slots_for_day(barber: Barber, day: date, duration_min: int, existing: list[Appointment], now: datetime) -> list[dict]:
    hours = _business_hours_for(day)
    if not hours or not barber.active:
        return []
    open_dt = datetime.combine(day, _parse_time_hhmm(hours[0], "Apertura"))
    close_dt = datetime.combine(day, _parse_time_hhmm(hours[1], "Cierre"))
    cursor = open_dt
    min_start = now + timedelta(minutes=5)
    slots = []
    while cursor + timedelta(minutes=duration_min) <= close_dt:
        available = cursor >= min_start and not any(_overlaps(cursor, duration_min, appt) for appt in existing)
        slots.append({"time": _slot_label(cursor), "iso": cursor.strftime("%Y-%m-%dT%H:%M"), "available": available})
        cursor += timedelta(minutes=BOOKING_SLOT_MIN)
    return slots


def _availability_payload(db, day: date, service_id: int, barber_id: int | None, requested_time: str | None):
    service = db.get(Service, service_id)
    if not service or not service.active:
        raise ValueError("Selecciona un servicio activo.")
    barbers = db.scalars(select(Barber).where(Barber.active.is_(True)).order_by(Barber.name)).all()
    if barber_id:
        barbers = [b for b in barbers if b.id == barber_id]
        if not barbers:
            raise ValueError("Selecciona un barbero activo.")
    grouped = _collect_day_appointments(db, day, [b.id for b in barbers])
    now = business_now()
    barber_payload = []
    for barber in barbers:
        slots = _barber_slots_for_day(barber, day, service.duration_min, grouped.get(barber.id, []), now)
        available_slots = [s for s in slots if s["available"]]
        requested = None
        if requested_time:
            requested = next((s for s in slots if s["time"] == requested_time), None)
        next_after_requested = None
        if requested and not requested["available"]:
            next_after_requested = next((s["time"] for s in available_slots if s["time"] > requested_time), None)
        barber_payload.append({
            "id": barber.id,
            "name": barber.name,
            "specialty": barber.specialty,
            "slots": slots,
            "available_slots": [s["time"] for s in available_slots],
            "requested_available": bool(requested and requested["available"]),
            "next_available_after_requested": next_after_requested,
            "next_available": available_slots[0]["time"] if available_slots else None,
        })
    hours = _business_hours_for(day)
    return {
        "date": day.isoformat(),
        "service": {"id": service.id, "name": service.name, "duration_min": service.duration_min, "price": str(service.price)},
        "business_hours": {"open": hours[0], "close": hours[1]} if hours else None,
        "closed": hours is None,
        "slot_minutes": BOOKING_SLOT_MIN,
        "barbers": barber_payload,
    }


def _public_booking_url() -> str:
    return "https://programaci-niii.onrender.com/reservar"


def _appointment_form(appointment: Appointment | None = None, error: str | None = None, form_values=None):
    with SessionLocal() as db:
        clients, barbers, services = _get_reference_data(db, appointment)
    return render_template(
        "nueva_cita.html",
        appointment=appointment,
        clients=clients,
        barbers=barbers,
        services=services,
        error=error,
        form_values=form_values or {},
        now_value=(appointment.starts_at.strftime("%Y-%m-%dT%H:%M") if appointment else (business_now() + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")),
    )


def _save_appointment(appointment_id: int | None = None):
    try:
        client_id = _parse_int(request.form.get("client_id"), "Cliente", 1, 2_147_483_647)
        barber_id = _parse_int(request.form.get("barber_id"), "Barbero", 1, 2_147_483_647)
        service_id = _parse_int(request.form.get("service_id"), "Servicio", 1, 2_147_483_647)
        starts_at = _parse_starts_at(request.form.get("starts_at"), allow_past=appointment_id is not None)
        duration_min = _parse_int(request.form.get("duration_min"), "La duración", 10, 480)
        price = _parse_price(request.form.get("price"))
    except ValueError as error:
        with SessionLocal() as db:
            appointment = db.get(Appointment, appointment_id) if appointment_id else None
            clients, barbers, services = _get_reference_data(db, appointment)
            return render_template("nueva_cita.html", appointment=appointment, clients=clients, barbers=barbers, services=services, error=str(error), form_values=request.form, now_value=request.form.get("starts_at", "")), 400

    try:
        with SessionLocal.begin() as db:
            appointment = db.get(Appointment, appointment_id) if appointment_id else None
            if appointment_id and not appointment:
                abort(404)
            barber = db.scalar(select(Barber).where(Barber.id == barber_id).with_for_update())
            client = db.get(Client, client_id)
            service = db.get(Service, service_id)
            keeps_barber = appointment is not None and appointment.barber_id == barber_id
            keeps_client = appointment is not None and appointment.client_id == client_id
            keeps_service = appointment is not None and appointment.service_id == service_id
            if not barber or (not barber.active and not keeps_barber):
                raise ValueError("Selecciona un barbero activo.")
            if not client or (not client.active and not keeps_client):
                raise ValueError("Selecciona un cliente activo.")
            if not service or (not service.active and not keeps_service):
                raise ValueError("Selecciona un servicio activo.")
            if starts_at.date() != (starts_at + timedelta(minutes=duration_min - 1)).date():
                raise ValueError("La cita debe terminar el mismo día en que comienza.")
            if not _within_business_hours(starts_at, duration_min):
                raise ValueError("La cita debe estar dentro del horario de atención.")
            if _has_overlap(db, barber_id, starts_at, duration_min, appointment_id):
                raise ValueError("Ese barbero ya tiene una cita en ese horario. Prueba con otra hora o persona.")
            if appointment is None:
                appointment = Appointment(client_id=client_id, barber_id=barber_id, service_id=service_id, starts_at=starts_at, duration_min=duration_min, price=price, status="confirmada", notes="")
                db.add(appointment)
            else:
                appointment.client_id = client_id
                appointment.barber_id = barber_id
                appointment.service_id = service_id
                appointment.starts_at = starts_at
                appointment.duration_min = duration_min
                appointment.price = price
                appointment.notes = ""
            db.flush()
        flash("Cita guardada. La agenda está al día.", "success")
        return redirect(url_for("citas", fecha=starts_at.date().isoformat()))
    except ValueError as error:
        with SessionLocal() as db:
            current = db.get(Appointment, appointment_id) if appointment_id else None
        return _appointment_form(appointment=current, error=str(error), form_values=request.form), 400


@app.get("/_app/health")
def health():
    return jsonify({"ok": True, "service": "barberia"}), 200


@app.get("/manus-routes.json")
def route_manifest():
    return send_from_directory(app.root_path, "public/manus-routes.json", mimetype="application/json")


@app.get("/")
def index():
    today = business_now().date()
    day_start = datetime.combine(today, time.min)
    day_end = day_start + timedelta(days=1)
    with SessionLocal() as db:
        appointments = db.scalars(
            select(Appointment).where(Appointment.starts_at >= day_start, Appointment.starts_at < day_end)
            .order_by(Appointment.starts_at, Appointment.id)
        ).all()
        non_cancelled = [item for item in appointments if item.status != "cancelada"]
        completed_revenue = sum((item.price for item in appointments if item.status == "completada"), Decimal("0.00"))
        active_barbers = db.scalar(select(func.count()).select_from(Barber).where(Barber.active.is_(True))) or 0
        active_clients = db.scalar(select(func.count()).select_from(Client).where(Client.active.is_(True))) or 0
    return render_template("index.html", appointments=appointments, today_count=len(non_cancelled), completed_revenue=completed_revenue, active_barbers=active_barbers, active_clients=active_clients, now=business_now())


@app.get("/citas")
def citas():
    selected_date = _parse_date(request.args.get("fecha"), business_now().date())
    status_filter = request.args.get("estado", "")
    barber_filter = request.args.get("barbero", "")
    search = (request.args.get("q") or "").strip()[:100]
    start_at = datetime.combine(selected_date, time.min)
    end_at = start_at + timedelta(days=1)
    query = select(Appointment).join(Client).join(Barber).join(Service).where(Appointment.starts_at >= start_at, Appointment.starts_at < end_at)
    if status_filter in STATUSES:
        query = query.where(Appointment.status == status_filter)
    if barber_filter.isdigit():
        query = query.where(Appointment.barber_id == int(barber_filter))
    if search:
        term = f"%{search}%"
        query = query.where(or_(Client.name.ilike(term), Client.phone.ilike(term), Barber.name.ilike(term), Service.name.ilike(term)))
    with SessionLocal() as db:
        appointments = db.scalars(query.order_by(Appointment.starts_at, Appointment.id)).all()
        barbers = db.scalars(select(Barber).where(Barber.active.is_(True)).order_by(Barber.name)).all()
    return render_template("citas.html", appointments=appointments, selected_date=selected_date, status_filter=status_filter, barber_filter=barber_filter, search=search, barbers=barbers)


@app.route("/citas/nueva", methods=["GET", "POST"])
def nueva_cita():
    if request.method == "POST":
        return _save_appointment()
    return _appointment_form()


@app.route("/citas/<int:appointment_id>/editar", methods=["GET", "POST"])
def editar_cita(appointment_id: int):
    if request.method == "POST":
        return _save_appointment(appointment_id)
    with SessionLocal() as db:
        appointment = db.get(Appointment, appointment_id)
        if not appointment:
            abort(404)
        return _appointment_form(appointment)


@app.post("/citas/<int:appointment_id>/estado")
def cambiar_estado_cita(appointment_id: int):
    status = request.form.get("status", "")
    if status not in STATUSES:
        flash("El estado seleccionado no es válido.", "error")
        return redirect(url_for("citas"))
    try:
        with SessionLocal.begin() as db:
            appointment = db.get(Appointment, appointment_id)
            if not appointment:
                abort(404)
            fecha = appointment.starts_at.date().isoformat()
            if status in ACTIVE_APPOINTMENT_STATUSES:
                barber = db.scalar(select(Barber).where(Barber.id == appointment.barber_id).with_for_update())
                client = db.get(Client, appointment.client_id)
                service = db.get(Service, appointment.service_id)
                if not barber or not barber.active:
                    raise ValueError("El barbero de esta cita no está activo.")
                if not client or not client.active:
                    raise ValueError("El cliente de esta cita no está activo.")
                if not service or not service.active:
                    raise ValueError("El servicio de esta cita no está activo.")
                if _has_overlap(db, appointment.barber_id, appointment.starts_at, appointment.duration_min, appointment_id):
                    raise ValueError("Ese barbero ya tiene otra cita en ese horario. Prueba con otra hora o persona.")
            appointment.status = status
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("citas"))
    flash(f"Cita actualizada: {STATUSES[status].lower()}.", "success")
    return redirect(url_for("citas", fecha=fecha))


@app.get("/clientes")
def clientes():
    search = (request.args.get("q") or "").strip()[:100]
    query = select(Client)
    if search:
        term = f"%{search}%"
        query = query.where(or_(Client.name.ilike(term), Client.phone.ilike(term), Client.email.ilike(term)))
    with SessionLocal() as db:
        rows = db.scalars(query.order_by(Client.active.desc(), Client.name)).all()
        total = db.scalar(select(func.count()).select_from(Client)) or 0
    return render_template("clientes.html", clients=rows, search=search, total=total, editing=None)


def _save_client(client_id: int | None = None):
    try:
        name = _valid_name(request.form.get("name"), "Nombre")
        phone = " ".join((request.form.get("phone") or "").split())
        if not phone or len(phone) > 40:
            raise ValueError("Escribe un teléfono de hasta 40 caracteres.")
        email = (request.form.get("email") or "").strip()[:160]
        if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("Escribe un correo electrónico válido.")
        notes = (request.form.get("notes") or "").strip()[:1000]
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("clientes"))
    with SessionLocal.begin() as db:
        client = db.get(Client, client_id) if client_id else Client()
        if client is None:
            abort(404)
        client.name, client.phone, client.email, client.notes = name, phone, email, notes
        if not client_id:
            db.add(client)
    flash("Cliente guardado.", "success")
    return redirect(url_for("clientes"))


@app.post("/clientes")
def crear_cliente():
    return _save_client()


@app.route("/clientes/<int:client_id>/editar", methods=["GET", "POST"])
def editar_cliente(client_id: int):
    with SessionLocal() as db:
        client = db.get(Client, client_id)
        if not client:
            abort(404)
        if request.method == "GET":
            clients = db.scalars(select(Client).order_by(Client.active.desc(), Client.name)).all()
            total = len(clients)
            return render_template("clientes.html", clients=clients, search="", total=total, editing=client)
    return _save_client(client_id)


@app.post("/clientes/<int:client_id>/estado")
def cambiar_estado_cliente(client_id: int):
    with SessionLocal.begin() as db:
        client = db.get(Client, client_id)
        if not client:
            abort(404)
        client.active = not client.active
        name, active = client.name, client.active
    flash(f"{name}: {'activo' if active else 'inactivo'}.", "success")
    return redirect(url_for("clientes"))


@app.get("/servicios")
def servicios():
    with SessionLocal() as db:
        rows = db.scalars(select(Service).order_by(Service.active.desc(), Service.name)).all()
    return render_template("servicios.html", services=rows, editing=None)


def _save_service(service_id: int | None = None):
    try:
        name = _valid_name(request.form.get("name"), "Nombre del servicio")
        description = (request.form.get("description") or "").strip()[:300]
        duration = _parse_int(request.form.get("duration_min"), "La duración", 10, 480)
        price = _parse_price(request.form.get("price"))
        if price < Decimal("5.00") or price > Decimal("7.00"):
            raise ValueError("El precio debe estar entre $5.00 y $7.00")
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("servicios"))
    with SessionLocal.begin() as db:
        service = db.get(Service, service_id) if service_id else Service()
        if service is None:
            abort(404)
        service.name, service.description, service.duration_min, service.price = name, description, duration, price
        if not service_id:
            db.add(service)
    flash("Servicio guardado.", "success")
    return redirect(url_for("servicios"))


@app.post("/servicios")
def crear_servicio():
    return _save_service()


@app.route("/servicios/<int:service_id>/editar", methods=["GET", "POST"])
def editar_servicio(service_id: int):
    with SessionLocal() as db:
        service = db.get(Service, service_id)
        if not service:
            abort(404)
        if request.method == "GET":
            services = db.scalars(select(Service).order_by(Service.active.desc(), Service.name)).all()
            return render_template("servicios.html", services=services, editing=service)
    return _save_service(service_id)


@app.post("/servicios/<int:service_id>/estado")
def cambiar_estado_servicio(service_id: int):
    with SessionLocal.begin() as db:
        service = db.get(Service, service_id)
        if not service:
            abort(404)
        service.active = not service.active
        name, active = service.name, service.active
    flash(f"{name}: {'activo' if active else 'inactivo'}.", "success")
    return redirect(url_for("servicios"))


@app.get("/barberos")
def barberos():
    with SessionLocal() as db:
        rows = db.scalars(select(Barber).order_by(Barber.active.desc(), Barber.name)).all()
    return render_template("barberos.html", barbers=rows, editing=None)


def _save_barber(barber_id: int | None = None):
    try:
        name = _valid_name(request.form.get("name"), "Nombre del barbero", 100)
        phone = " ".join((request.form.get("phone") or "").split())[:40]
        specialty = (request.form.get("specialty") or "").strip()[:100]
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("barberos"))
    with SessionLocal.begin() as db:
        barber = db.get(Barber, barber_id) if barber_id else Barber()
        if barber is None:
            abort(404)
        barber.name, barber.phone, barber.specialty = name, phone, specialty
        if not barber_id:
            db.add(barber)
    flash("Barbero guardado.", "success")
    return redirect(url_for("barberos"))


@app.post("/barberos")
def crear_barbero():
    return _save_barber()


@app.route("/barberos/<int:barber_id>/editar", methods=["GET", "POST"])
def editar_barbero(barber_id: int):
    with SessionLocal() as db:
        barber = db.get(Barber, barber_id)
        if not barber:
            abort(404)
        if request.method == "GET":
            barbers = db.scalars(select(Barber).order_by(Barber.active.desc(), Barber.name)).all()
            return render_template("barberos.html", barbers=barbers, editing=barber)
    return _save_barber(barber_id)


@app.post("/barberos/<int:barber_id>/estado")
def cambiar_estado_barbero(barber_id: int):
    with SessionLocal.begin() as db:
        barber = db.get(Barber, barber_id)
        if not barber:
            abort(404)
        barber.active = not barber.active
        name, active = barber.name, barber.active
    flash(f"{name}: {'activo' if active else 'inactivo'}.", "success")
    return redirect(url_for("barberos"))


@app.get("/reportes")
def reportes():
    default_end = business_now().date()
    default_start = default_end - timedelta(days=29)
    start_date = _parse_date(request.args.get("desde"), default_start)
    end_date = _parse_date(request.args.get("hasta"), default_end)
    if end_date < start_date:
        flash("La fecha final debe ser igual o posterior a la inicial.", "error")
        start_date, end_date = default_start, default_end
    if (end_date - start_date).days > 365:
        start_date = end_date - timedelta(days=365)
        flash("El periodo máximo del reporte es de 366 días; se ajustó la fecha inicial.", "error")
    begin = datetime.combine(start_date, time.min)
    end = datetime.combine(end_date + timedelta(days=1), time.min)
    with SessionLocal() as db:
        rows = db.scalars(select(Appointment).where(Appointment.starts_at >= begin, Appointment.starts_at < end).order_by(Appointment.starts_at)).all()
    completed = [row for row in rows if row.status == "completada"]
    revenue = sum((row.price for row in completed), Decimal("0.00"))
    service_data: dict[str, dict] = defaultdict(lambda: {"count": 0, "revenue": Decimal("0.00")})
    barber_data: dict[str, dict] = defaultdict(lambda: {"count": 0, "revenue": Decimal("0.00")})
    for row in completed:
        service_data[row.service.name]["count"] += 1
        service_data[row.service.name]["revenue"] += row.price
        barber_data[row.barber.name]["count"] += 1
        barber_data[row.barber.name]["revenue"] += row.price
    popular_services = sorted(service_data.items(), key=lambda item: (-item[1]["count"], item[0]))
    barber_activity = sorted(barber_data.items(), key=lambda item: (-item[1]["count"], item[0]))
    max_service_count = max((item[1]["count"] for item in popular_services), default=1)
    max_barber_count = max((item[1]["count"] for item in barber_activity), default=1)
    status_counts = {key: sum(1 for row in rows if row.status == key) for key in STATUSES}
    return render_template("reportes.html", start_date=start_date, end_date=end_date, total_appointments=len(rows), completed_count=len(completed), revenue=revenue, popular_services=popular_services, barber_activity=barber_activity, max_service_count=max_service_count, max_barber_count=max_barber_count, status_counts=status_counts, cancelled_count=status_counts["cancelada"])


@app.get("/reservar")
def reservar():
    with SessionLocal() as db:
        services = db.scalars(select(Service).where(Service.active.is_(True)).order_by(Service.name)).all()
        barbers = db.scalars(select(Barber).where(Barber.active.is_(True)).order_by(Barber.name)).all()
    return render_template(
        "reservar.html",
        services=services,
        barbers=barbers,
        min_date=business_now().date().isoformat(),
        booking_url=_public_booking_url(),
    )


@app.get("/api/disponibilidad")
def disponibilidad_api():
    try:
        day = _parse_date(request.args.get("fecha"), business_now().date())
        if day < business_now().date():
            raise ValueError("La fecha no puede estar en el pasado.")
        service_id = _parse_int(request.args.get("servicio_id"), "Servicio", 1, 2_147_483_647)
        barber_raw = (request.args.get("barbero_id") or "").strip()
        barber_id = _parse_int(barber_raw, "Barbero", 1, 2_147_483_647) if barber_raw else None
        requested_time = (request.args.get("hora") or "").strip() or None
        if requested_time:
            _parse_time_hhmm(requested_time, "Hora")
        with SessionLocal() as db:
            payload = _availability_payload(db, day, service_id, barber_id, requested_time)
        return jsonify(payload)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400


def _get_or_create_public_client(db, name: str, phone: str, email: str):
    normalized_phone = re.sub(r"\s+", " ", phone).strip()
    normalized_email = email.strip().lower()
    client = None
    if normalized_email:
        client = db.scalar(select(Client).where(func.lower(Client.email) == normalized_email).order_by(Client.id))
    if not client:
        client = db.scalar(select(Client).where(Client.phone == normalized_phone).order_by(Client.id))
    if client:
        client.name = name
        client.phone = normalized_phone
        if normalized_email:
            client.email = normalized_email
        if not client.active:
            client.active = True
        return client
    client = Client(name=name, phone=normalized_phone, email=normalized_email, notes="Registrado desde reserva pública")
    db.add(client)
    db.flush()
    return client


@app.post("/reservar")
def crear_reserva_publica():
    try:
        name = _valid_name(request.form.get("name"), "Nombre")
        phone = " ".join((request.form.get("phone") or "").split())
        if not phone or len(phone) > 40:
            raise ValueError("Escribe un teléfono de hasta 40 caracteres.")
        email = (request.form.get("email") or "").strip()[:160]
        if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("Escribe un correo electrónico válido.")
        service_id = _parse_int(request.form.get("service_id"), "Servicio", 1, 2_147_483_647)
        barber_raw = (request.form.get("barber_id") or "").strip()
        barber_id = _parse_int(barber_raw, "Barbero", 1, 2_147_483_647) if barber_raw else None
        starts_at = _parse_starts_at(request.form.get("starts_at"))
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("reservar"))

    try:
        with SessionLocal.begin() as db:
            service = db.get(Service, service_id)
            if not service or not service.active:
                raise ValueError("Selecciona un servicio activo.")
            if not _within_business_hours(starts_at, service.duration_min):
                raise ValueError("La cita debe estar dentro del horario de atención.")

            candidate_barbers = []
            if barber_id:
                barber = db.scalar(select(Barber).where(Barber.id == barber_id).with_for_update())
                if not barber or not barber.active:
                    raise ValueError("Selecciona un barbero activo.")
                candidate_barbers = [barber]
            else:
                candidate_barbers = db.scalars(select(Barber).where(Barber.active.is_(True)).order_by(Barber.name).with_for_update()).all()
                if not candidate_barbers:
                    raise ValueError("No hay barberos disponibles.")

            chosen = None
            for barber in candidate_barbers:
                if not _has_overlap(db, barber.id, starts_at, service.duration_min):
                    chosen = barber
                    break
            if not chosen:
                # devolver info útil
                raise ValueError("Ese horario ya no está disponible. Selecciona otra hora o barbero.")

            client = _get_or_create_public_client(db, name, phone, email)
            appointment = Appointment(
                client_id=client.id,
                barber_id=chosen.id,
                service_id=service.id,
                starts_at=starts_at,
                duration_min=service.duration_min,
                price=service.price,
                status="confirmada",
                notes="Reserva creada por el cliente",
            )
            db.add(appointment)
            db.flush()
            appt_id = appointment.id
            chosen_name = chosen.name
            service_name = service.name
            duration = service.duration_min
            price = service.price
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("reservar"))

    return render_template(
        "reserva_confirmada.html",
        appointment_id=appt_id,
        starts_at=starts_at,
        barber_name=chosen_name,
        service_name=service_name,
        duration=duration,
        price=price,
        booking_url=_public_booking_url(),
    )


@app.get("/admin/reservas/qr")
def reserva_qr():
    return render_template(
        "reserva_qr.html",
        booking_url=_public_booking_url(),
    )


@app.get("/admin/reservas/qr.png")
def reserva_qr_png():
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M

    target = _public_booking_url()
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=12, border=2)
    qr.add_data(target)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1c2520", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")  # pyright: ignore[reportCallIssue]
    buf.seek(0)
    return Response(buf.getvalue(), mimetype="image/png", headers={"Cache-Control": "no-store"})


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="No encontramos esa sección o registro."), 404


@app.errorhandler(400)
def bad_request(error):
    return render_template("error.html", code=400, message=getattr(error, "description", "La solicitud no es válida.")), 400


if __name__ == "__main__":
    port = int(os.getenv("PORT", "3000"))
    print(f"Servidor listo en http://127.0.0.1:{port}", flush=True)
    app.run(host="0.0.0.0", port=port, debug=False)
