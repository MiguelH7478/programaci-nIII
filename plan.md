# Plan — Sistema de barbería

## Base técnica y alcance

El repositorio `MiguelH7478/programaci-nIII` contiene una aplicación Flask: `app.py`, `requeriments.txt` y las plantillas `base.html`, `index.html`, `nueva_cita.html` y `reportes.html`; estos archivos están vacíos. Se conservará y completará esa organización, en lugar de reemplazarla por un framework ajeno a la base. El nuevo proyecto web usará Python, Flask, Jinja, HTML/CSS/JavaScript y la base de datos MySQL gestionada para persistir citas, clientes, barberos y servicios. No se configurará inicio de sesión ni publicación pública sin solicitarlo.

La aplicación ofrecerá un panel de resumen, agenda de citas con creación/edición/cancelación y cambio de estado, administración de clientes, catálogo de servicios y barberos, búsqueda/filtros y reportes básicos por periodo (citas, ingresos estimados, servicios populares y actividad por barbero). La agenda evitará solapamientos para un mismo barbero y validará datos y duración/precio. Los reportes calcularán sobre citas completadas; las canceladas no contarán como ingreso. Se incluirán datos de ejemplo iniciales que podrán reemplazarse desde la interfaz, sin sobrescribir cambios de usuarios al reiniciar.

## Estructura prevista

- `app.py`: configuración Flask, rutas de páginas y API, validación y manejo de errores.
- `db.py` y `schema.sql` (o equivalente): conexión mediante `DATABASE_URL`, esquema e inicialización idempotente de tablas MySQL; migraciones/adiciones no destructivas.
- `templates/base.html`: estructura compartida, navegación y mensajes.
- `templates/index.html`: panel operativo y agenda del día.
- `templates/nueva_cita.html`: formulario de alta/edición de cita.
- `templates/reportes.html`: indicadores y visualizaciones.
- `templates/clientes.html`, `servicios.html`, `barberos.html`: mantenimiento de catálogos.
- `static/css/` y `static/js/`: estilos adaptables e interacciones del calendario, tablas y reportes.
- `requeriments.txt`, `Dockerfile` y documentación: dependencias y ejecución.

## Diseño

Tres direcciones candidatas de baja probabilidad (estimaciones de cola): **industrial de taller, cobre y carbón (0.08)**; **club clásico, crema y verde botella (0.06)**; **editorial minimalista, marfil y tinta (0.04)**. Se propone la primera: estética de taller contemporáneo, sin fotografías decorativas que distraigan de la operación.

- **Movimiento:** diseño editorial industrial contemporáneo, inspirado en señalética de taller y herramientas de oficio.
- **Principios:** jerarquía operativa inmediata; información legible; superficies cálidas con alto contraste; controles compactos y consistentes.
- **Color:** carbón profundo para navegación y estructura, marfil cálido para el espacio de trabajo y cobre quemado como acento propio para acciones y estados destacados.
- **Composición:** navegación lateral persistente en escritorio, cabecera operativa y contenido por secciones; en móvil, navegación compacta y agenda en tarjetas desplazables.
- **Motivos:** monograma geométrico de navaja y peine; separadores finos tipo regla; etiquetas de estado en tonos sobrios.
- **Interacción y movimiento:** acciones directas, confirmación antes de cancelar, estados vacíos útiles y transiciones breves; sin animaciones que ralenticen tareas.
- **Tipografía:** Manrope para interfaz y cifras, con una serif de contraste moderado reservada a titulares de marca.
- **Marca:** una herramienta digital para una barbería ágil, ordenada y cercana; personalidad precisa, artesanal y actual. Voz directa: «La agenda, bajo control.» y «Cada silla, en su hora.»
- **Logotipo:** monograma original “BN” construido como cruce de una navaja abierta y un peine; color distintivo cobre quemado.

## Entrega

Desarrollar en el proyecto web gestionado, mantener el código basado en la estructura del repositorio, verificar diagnósticos y ejecución, y guardar el cambio en un checkpoint de Manus. No publicar el sitio ni alterar el repositorio remoto original sin una instrucción explícita.
