"""Conexión y esquema persistente de la aplicación."""
from __future__ import annotations

import os
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

ROOT = Path(__file__).resolve().parent
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    instance_dir = ROOT / "instance"
    instance_dir.mkdir(exist_ok=True)
    DATABASE_URL = f"sqlite:///{instance_dir / 'barberia.db'}"

url = make_url(DATABASE_URL)
connect_args: dict = {}
if url.get_backend_name() == "mysql":
    # La base gestionada es MySQL-compatible. Fijamos PyMySQL y negociamos TLS
    # con los certificados de confianza del sistema; la contraseña vive solo en DATABASE_URL.
    url = url.set(drivername="mysql+pymysql")
    connect_args = {"connect_timeout": 10, "ssl": {}}
elif url.get_backend_name() == "sqlite":
    connect_args = {"check_same_thread": False, "timeout": 20}

engine = create_engine(
    url,
    future=True,
    pool_pre_ping=True,
    pool_recycle=1800,
    connect_args=connect_args,
)

if url.get_backend_name() == "sqlite":
    @event.listens_for(engine, "connect")
    def _enable_sqlite_constraints(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=20000")
        cursor.close()


class Base(DeclarativeBase):
    pass


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
