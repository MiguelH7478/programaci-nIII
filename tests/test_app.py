"""Pruebas de integración aisladas: nunca conectan con la base gestionada del proyecto."""
from __future__ import annotations

import os
import re
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

_TEST_HOME = tempfile.TemporaryDirectory(prefix="barberia-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TEST_HOME.name) / 'test.db'}"
os.environ["SECRET_KEY"] = "clave-de-pruebas-no-productiva"
os.environ["BARBERIA_TIMEZONE"] = "America/Chicago"

from app import app, business_now  # noqa: E402
from db import SessionLocal, engine  # noqa: E402
from models import Appointment, Barber, Client, Service  # noqa: E402
from sqlalchemy import select  # noqa: E402


class BarberiaFlowsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    def setUp(self):
        self.client = app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as state:
            self.csrf = state["csrf_token"]

    def post_data(self, extra=None):
        data = {"csrf_token": self.csrf}
        if extra:
            data.update(extra)
        return data

    def appointment_payload(self, starts_at, barber_id, price="450.00"):
        with SessionLocal() as db:
            client_id = db.scalar(select(Client.id).order_by(Client.id))
            service_id = db.scalar(select(Service.id).order_by(Service.id))
        return self.post_data({
            "client_id": str(client_id),
            "barber_id": str(barber_id),
            "service_id": str(service_id),
            "starts_at": starts_at.strftime("%Y-%m-%dT%H:%M"),
            "duration_min": "45",
            "price": price,
            "notes": "Cita de prueba aislada",
        })

    def test_pages_and_health_are_available(self):
        for path in ["/_app/health", "/", "/citas", "/citas/nueva", "/clientes", "/servicios", "/barberos", "/reportes"]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)

    def test_csrf_blocks_post_without_token(self):
        response = self.client.post("/clientes", data={"name": "Sin token", "phone": "123"})
        self.assertEqual(response.status_code, 400)

    def test_create_appointment_and_reject_barber_overlap(self):
        with SessionLocal() as db:
            barber_id = db.scalar(select(Barber.id).order_by(Barber.id))
        start = (business_now() + timedelta(days=5)).replace(hour=13, minute=0)
        first = self.client.post("/citas/nueva", data=self.appointment_payload(start, barber_id), follow_redirects=False)
        self.assertEqual(first.status_code, 302)
        overlap = self.client.post("/citas/nueva", data=self.appointment_payload(start + timedelta(minutes=30), barber_id), follow_redirects=False)
        self.assertEqual(overlap.status_code, 400)
        self.assertIn("ya tiene una cita", overlap.get_data(as_text=True))
        with SessionLocal() as db:
            rows = db.scalars(select(Appointment).where(Appointment.starts_at == start)).all()
            self.assertEqual(len(rows), 1)

    def test_completed_appointment_is_counted_in_report(self):
        with SessionLocal() as db:
            barber_id = db.scalar(select(Barber.id).order_by(Barber.id))
        start = (business_now() + timedelta(days=8)).replace(hour=14, minute=0)
        created = self.client.post("/citas/nueva", data=self.appointment_payload(start, barber_id, "880.25"), follow_redirects=False)
        self.assertEqual(created.status_code, 302)
        with SessionLocal() as db:
            appointment_id = db.scalar(select(Appointment.id).where(Appointment.starts_at == start))
        changed = self.client.post(f"/citas/{appointment_id}/estado", data=self.post_data({"status": "completada"}), follow_redirects=False)
        self.assertEqual(changed.status_code, 302)
        report = self.client.get(f"/reportes?desde={start.date().isoformat()}&hasta={start.date().isoformat()}")
        self.assertEqual(report.status_code, 200)
        self.assertIn("$880.25", report.get_data(as_text=True))

    def test_client_create_and_search(self):
        created = self.client.post("/clientes", data=self.post_data({"name": "Cliente de prueba", "phone": "+52 55 9999 8888", "email": "prueba@example.com", "notes": "Sin cambios en datos de producción"}), follow_redirects=False)
        self.assertEqual(created.status_code, 302)
        found = self.client.get("/clientes?q=Cliente+de+prueba")
        self.assertEqual(found.status_code, 200)
        self.assertIn("Cliente de prueba", found.get_data(as_text=True))

    def test_edit_appointment_lists_each_reference_once(self):
        with SessionLocal() as db:
            appointment = db.scalars(select(Appointment).order_by(Appointment.id)).first()
            assert appointment is not None
            appointment_id = appointment.id
            expected = {
                "client_id": appointment.client_id,
                "barber_id": appointment.barber_id,
                "service_id": appointment.service_id,
            }
        html = self.client.get(f"/citas/{appointment_id}/editar").get_data(as_text=True)
        for field, value in expected.items():
            match = re.search(rf'name="{field}"[^>]*>(.*?)</select>', html, re.S)
            assert match is not None
            values = re.findall(r'value="(\d+)"', match.group(1))
            self.assertEqual(values.count(str(value)), 1)

    def test_status_change_redirects_only_to_internal_page(self):
        with SessionLocal() as db:
            appointment_id = db.scalar(select(Appointment.id).order_by(Appointment.id))
        response = self.client.post(
            f"/citas/{appointment_id}/estado",
            data=self.post_data({"status": "completada"}),
            headers={"Referer": "https://evil.example/phish"},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].startswith("/citas"))

    def test_reactivating_cancelled_appointment_checks_overlap(self):
        with SessionLocal() as db:
            barber_id = db.scalar(select(Barber.id).order_by(Barber.id))
        start = (business_now() + timedelta(days=12)).replace(hour=10, minute=0)
        created = self.client.post("/citas/nueva", data=self.appointment_payload(start, barber_id), follow_redirects=False)
        self.assertEqual(created.status_code, 302)
        with SessionLocal() as db:
            first_id = db.scalar(select(Appointment.id).where(Appointment.starts_at == start))
        self.client.post(f"/citas/{first_id}/estado", data=self.post_data({"status": "cancelada"}), follow_redirects=False)
        self.client.post("/citas/nueva", data=self.appointment_payload(start, barber_id), follow_redirects=False)
        reactivated = self.client.post(
            f"/citas/{first_id}/estado",
            data=self.post_data({"status": "confirmada"}),
            follow_redirects=True,
        )
        self.assertIn("ya tiene otra cita", reactivated.get_data(as_text=True))
        with SessionLocal() as db:
            statuses = db.scalars(select(Appointment.status).where(Appointment.starts_at == start).order_by(Appointment.id)).all()
        self.assertIn("cancelada", statuses)

    def test_edit_appointment_can_keep_inactive_client(self):
        with SessionLocal() as db:
            barber_id = db.scalar(select(Barber.id).order_by(Barber.id))
            client_id = db.scalar(select(Client.id).order_by(Client.id))
        start = (business_now() + timedelta(days=16)).replace(hour=11, minute=0)
        created = self.client.post("/citas/nueva", data=self.appointment_payload(start, barber_id), follow_redirects=False)
        self.assertEqual(created.status_code, 302)
        with SessionLocal() as db:
            appointment_id = db.scalar(select(Appointment.id).where(Appointment.starts_at == start))
        self.client.post(f"/clientes/{client_id}/estado", data=self.post_data({}), follow_redirects=False)
        response = self.client.post(f"/citas/{appointment_id}/editar", data=self.appointment_payload(start, barber_id), follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        with SessionLocal() as db:
            saved = db.get(Appointment, appointment_id)
            assert saved is not None
            self.assertEqual(saved.client_id, client_id)
        self.client.post(f"/clientes/{client_id}/estado", data=self.post_data({}), follow_redirects=False)

    @unittest.skipIf(
        "SESSION_COOKIE_SECURE" in os.environ or "SESSION_COOKIE_SAMESITE" in os.environ,
        "Configuración explícita de cookies en el entorno",
    )
    def test_session_cookies_default_to_local_http(self):
        self.assertFalse(app.config["SESSION_COOKIE_SECURE"])
        self.assertEqual(app.config["SESSION_COOKIE_SAMESITE"], "Lax")

    def test_barber_name_respects_database_limit(self):
        long_name = "X" * 101
        response = self.client.post(
            "/barberos",
            data=self.post_data({"name": long_name, "phone": "123"}),
            follow_redirects=True,
        )
        self.assertIn("100 caracteres", response.get_data(as_text=True))
        with SessionLocal() as db:
            self.assertIsNone(db.scalar(select(Barber).where(Barber.name == long_name)))

    def test_security_headers_and_no_inline_handlers(self):
        response = self.client.get("/")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        self.assertNotIn("onclick=", response.get_data(as_text=True))

    def test_stylesheet_parses_without_errors(self):
        try:
            import tinycss2
        except ImportError:
            self.skipTest("tinycss2 no instalado")
        css_path = Path(__file__).resolve().parents[1] / "static" / "css" / "style.css"
        rules = tinycss2.parse_stylesheet(css_path.read_text(encoding="utf-8"), skip_whitespace=True, skip_comments=True)
        self.assertEqual([node for node in rules if node.type == "error"], [])

    @classmethod
    def tearDownClass(cls):
        engine.dispose()
        _TEST_HOME.cleanup()


if __name__ == "__main__":
    unittest.main()
