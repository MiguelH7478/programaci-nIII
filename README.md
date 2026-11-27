# Sistema de Barbería

Aplicación de gestión construida sobre la estructura Flask/Jinja del repositorio original `MiguelH7478/programaci-nIII` («Mi humilde aportación al proyecto»). Incluye agenda, citas, clientes, servicios, barberos y reportes en español.

## Requisitos y desarrollo local

Se necesita Python 3.12 o posterior. Instala las dependencias y ejecuta el servidor:

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\\Scripts\\activate
python -m pip install -r requirements.txt
python app.py
```

Abre `http://127.0.0.1:3000`. Sin `DATABASE_URL`, el desarrollo local crea `instance/barberia.db` en SQLite. Al iniciar por primera vez en una base vacía, se insertan registros de muestra una sola vez; las tablas y la siembra no reemplazan las modificaciones posteriores.

## Base de datos y zona horaria

En el proyecto gestionado, `DATABASE_URL` apunta a la base MySQL persistente. Se configura TLS al usar MySQL. Las citas guardan su fecha y hora como hora local del negocio (sin conversión automática entre husos). Configura `BARBERIA_TIMEZONE` con una zona IANA adecuada a la barbería; el valor predeterminado es `America/Chicago`. La clave de sesión puede fijarse mediante `SECRET_KEY`; el sitio no implementa autenticación.

## Capacidades

La prevención de solapamientos se valida al guardar y bloquea la fila del barbero durante la operación en MySQL. Cancelar conserva la cita en el historial. El catálogo usa estados activo/inactivo en vez de borrar elementos referenciados. Los ingresos de los reportes cuentan únicamente citas completadas.

## Publicación

El contenedor está declarado para una posible publicación futura y responde en `/_app/health`. La publicación no se ejecuta automáticamente; la aplicación no incluye cuentas ni control de acceso, por lo que no debe exponerse públicamente sin añadir una política de autenticación adecuada.
