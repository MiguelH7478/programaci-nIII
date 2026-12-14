
CITA AGIL

MIGUEL ANGEL HERRERA HERRERA SMTR036425
ELIAS EZEQUIEL GOMEZ MEDINA SMTR010225
MARLON MOISES SEGOVIA HENRRIQUEZ SMTR171725

![alt text](logo-1.svg)






# Sistema de Barbería

**Manual de usuario:** [Manual_de_usuario_CITA_AGIL.pdf](Manual_de_usuario_CITA_AGIL.pdf) · **Base de datos:** `instance/barberia.db` (SQLite, con datos de ejemplo)

Aplicación de gestión construida sobre la estructura Flask/Jinja del repositorio original `MiguelH7478/programaci-nIII` («Mi humilde aportación al proyecto»). Incluye agenda, citas, clientes, servicios, barberos y reportes en español.

## Ejecución rápida

Se necesita Python 3.12 o posterior. Desde la carpeta del proyecto:

```bash
python start.py
```

En Linux/macOS también sirve `./run.sh` y en Windows `run.bat`. El lanzador crea `.venv` si no existe, instala las dependencias solo cuando `requirements.txt` cambia, elige un puerto libre a partir del 3000 y espera a que `/_app/health` responda antes de imprimir la URL. Para forzar un puerto, define `PORT=3000`.

Si prefieres hacerlo manualmente:

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```

`python app.py` directo solo funciona si ese intérprete tiene Flask y SQLAlchemy instalados; si aparece `ModuleNotFoundError`, usa `start.py`. Abre la URL que imprime la consola (normalmente `http://127.0.0.1:3000`). Sin `DATABASE_URL`, el desarrollo local crea `instance/barberia.db` en SQLite. Al iniciar por primera vez en una base vacía, se insertan registros de muestra una sola vez; las tablas y la siembra no reemplazan las modificaciones posteriores.

## Base de datos y zona horaria

En el proyecto gestionado, `DATABASE_URL` apunta a la base MySQL persistente. Se configura TLS al usar MySQL. Las citas guardan su fecha y hora como hora local del negocio (sin conversión automática entre husos). Configura `BARBERIA_TIMEZONE` con una zona IANA adecuada a la barbería; el valor predeterminado es `America/El_Salvador`. La clave de sesión puede fijarse mediante `SECRET_KEY`; el sitio no implementa autenticación.

Las cookies de sesión usan `SameSite=Lax` y no son `Secure` por defecto, para que los formularios funcionen en `http://127.0.0.1:3000`. En un despliegue HTTPS configura `SESSION_COOKIE_SECURE=true`. Si necesitas `SameSite=None` (por ejemplo, para integrar la app en un iframe de otro sitio), define `SESSION_COOKIE_SAMESITE=None`; en ese caso la app fuerza cookies `Secure` porque los navegadores lo exigen.

## Capacidades

La prevención de solapamientos se valida al guardar y al reactivar citas, y bloquea la fila del barbero durante la operación en MySQL. Cancelar conserva la cita en el historial. El catálogo usa estados activo/inactivo en vez de borrar elementos referenciados. Los ingresos de los reportes cuentan únicamente citas completadas. Las respuestas incluyen cabeceras de seguridad (CSP sin scripts en línea, `X-Frame-Options`, `Referrer-Policy` y HSTS en HTTPS) y todos los formularios de cambio exigen token CSRF.

## Reserva pública y QR

Los clientes pueden registrarse y agendarse desde `/reservar`, eligiendo servicio, barbero (o cualquiera disponible), fecha y hora. La API `/api/disponibilidad` calcula horarios libres según horario de atención (lun-vie 09:00-18:00, sáb 09:00-16:00, dom cerrado), duración del servicio y citas activas; si un horario está ocupado muestra alternativas disponibles. El panel admin incluye `/admin/reservas/qr` con QR descargable/imprimible, URL copiable y acceso directo a la reserva. Para hosting público configura `PUBLIC_BASE_URL=https://programaci-niii.onrender.com` (o tu dominio) para que el QR apunte al dominio correcto.

## Publicación

El contenedor está declarado para una posible publicación futura y responde en `/_app/health`. La publicación no se ejecuta automáticamente; la aplicación no incluye cuentas ni control de acceso, por lo que no debe exponerse públicamente sin añadir una política de autenticación adecuada.
