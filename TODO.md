# TODO — Sistema de barbería

## 1. Completar la base existente de Flask y conservar su organización
- Usar como base el repositorio `MiguelH7478/programaci-nIII`, que contiene `app.py`, `requeriments.txt` y las plantillas `templates/base.html`, `templates/index.html`, `templates/nueva_cita.html` y `templates/reportes.html`; dichos archivos estaban vacíos al inspeccionarlos.
- Completar la organización Flask/Jinja existente, no reemplazarla por un framework ajeno a la base.
- Entregar `app.py` con configuración Flask, rutas de páginas y API, validación y manejo de errores; dependencias y documentación de ejecución; estructura compartida, panel, formulario y reportes; y las páginas para clientes, servicios y barberos.
- Proporcionar conexión de base de datos mediante `DATABASE_URL`, esquema persistente e inicialización idempotente de tablas MySQL con cambios no destructivos.

## 2. Operar agenda y citas de barbería
- Proporcionar agenda de citas con creación, edición, cancelación y cambio de estado.
- Validar los datos, la duración y el precio de cada cita o servicio.
- Evitar solapamientos de horarios para un mismo barbero.
- Mostrar panel de resumen y agenda del día; permitir búsqueda y filtros.

## 3. Administrar clientes, catálogo y personal
- Permitir administración de clientes.
- Permitir administración del catálogo de servicios.
- Permitir administración de barberos.

## 4. Consultar reportes operativos por periodo
- Proporcionar reportes por periodo con citas, ingresos estimados, servicios populares y actividad por barbero.
- Calcular los reportes de ingresos sobre citas completadas; las citas canceladas no cuentan como ingreso.

## 5. Entregar interfaz adaptable con la dirección visual aprobada
- Aplicar el diseño industrial contemporáneo aprobado, con carbón, marfil cálido y cobre quemado, jerarquía operativa legible, navegación lateral en escritorio y navegación compacta con agenda en tarjetas desplazables en móvil.
- Incluir el monograma conceptual BN de navaja y peine, separadores finos y etiquetas de estado sobrias; usar Manrope para interfaz y cifras y una serif de contraste moderado en titulares de marca.
- Mantener acciones directas, estados vacíos útiles y transiciones breves; pedir confirmación antes de cancelar.
- Mantener la voz de marca directa, incluyendo «La agenda, bajo control.» y «Cada silla, en su hora.»

## 6. Persistir datos iniciales sin sobrescribir cambios
- Incluir datos de ejemplo iniciales reemplazables desde la interfaz.
- No sobrescribir cambios de usuarios al reiniciar.

## 7. Respetar límites de autorización y entregar el proyecto
- No configurar inicio de sesión ni publicación pública sin solicitarlo.
- No modificar el repositorio remoto original sin instrucción explícita.
- Verificar diagnósticos y ejecución y guardar el cambio implementado en un checkpoint de Manus.
