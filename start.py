from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app.py"
VENV = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MARKER = VENV / ".dependencies-ready"


def _free_port(preferred: int) -> int:
    for port in range(preferred, preferred + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    return preferred


def _prepare_python() -> Path:
    if not PYTHON.exists():
        subprocess.check_call([sys.executable, "-m", "venv", str(VENV)])
    needs_install = not MARKER.exists() or MARKER.stat().st_mtime < REQUIREMENTS.stat().st_mtime
    if needs_install:
        subprocess.check_call([str(PYTHON), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(REQUIREMENTS)])
        MARKER.write_text("ok", encoding="utf-8")
    return PYTHON


def main() -> int:
    try:
        python = _prepare_python()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"No se pudo preparar el entorno: {error}", file=sys.stderr)
        return 1

    requested_port = os.getenv("PORT", "").strip()
    port = int(requested_port) if requested_port.isdigit() else _free_port(3000)
    env = os.environ.copy()
    env["PORT"] = str(port)
    print("Iniciando la barbería...", flush=True)
    process = subprocess.Popen([str(python), str(APP)], cwd=ROOT, env=env)
    health = f"http://127.0.0.1:{port}/_app/health"
    deadline = time.monotonic() + 20
    ready = False
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return process.returncode
        try:
            with urllib.request.urlopen(health, timeout=1) as response:
                if response.status == 200:
                    ready = True
                    break
        except OSError:
            time.sleep(0.25)
    print(f"Abre http://127.0.0.1:{port}", flush=True)
    if not ready:
        print("El servidor todavía no responde; revisa los mensajes de error anteriores.", flush=True)
    try:
        return process.wait()
    except KeyboardInterrupt:
        process.terminate()
        return process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
