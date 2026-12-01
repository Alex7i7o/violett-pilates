# Auditoría Comparativa: WordPress (`gestion-reservas`) vs. FireSeed (Violett Estética)

**Fecha de auditoría:** 1 de diciembre de 2026  
**Fuentes auditadas:**
- **Versión Legacy WordPress:** `C:\Users\Alex\Local Sites\reservas-app\app\public\wp-content\plugins\gestion-reservas\` (PHP + ACF + JS Vanilla + prototipo `fireset-ui`)
- **Versión Actual FireSeed:** `engine/plugins/estetica_servicios/`, `estetica_paquetes/`, `estetica_agenda/`, plugins compartidos (`auth`, `pagos`, `comunicaciones`, `webpush`, `analitica`, `resenas`) y `config_estetica/client-config.json`

---

## 1. Resumen Ejecutivo y Veredicto

La migración a **FireSeed (Django + React 19 + `fireseed-ui` + PostgreSQL)** ya **supera ampliamente a WordPress en arquitectura, UX móvil, seguridad y sincronización de Google Calendar** (hoy hacemos CRUD completo de eventos en Calendar sin dejar eventos huérfanos al cancelar/reprogramar).

Sin embargo, **todavía NO tenemos el 100% de paridad operativa para salir a producción en Estética**. La auditoría de código línea por línea detectó:

- **Paridad funcional general estimada:** **~72%**
- **4 bugs / brechas bloqueantes (P0)** que hoy impiden operar en producción (incluyendo un `ReferenceError` fatal al intentar acreditar créditos a un paciente desde el Admin, webhooks de Mercado Pago sin `notification_url`, WhatsApp/Emails/WebPush desconectados en Estética y Google Calendar apuntando al email de desarrollo).
- **5 reglas de negocio que existían en WordPress y faltan en FireSeed (P1)** (regla de 24hs para cancelar/reprogramar, vencimiento real de billeteras, reserva directa de sesión única o sin cobro con toggle de Mercado Pago, filtro de horarios pasados del día de hoy, y panel global de billeteras/paquetes).
- **6 brechas de paridad / desacople Pilates-Estética (P2)** (Google Login, descripción/imagen en `ServiciosAdmin`, analítica acoplada a Pilates, `ConfiguracionAdmin` con datos de Pilates, Bot IA + crons de recordatorios/recuperación, y vista admin de reseñas).

---

## 2. Cómo Funcionaba la Versión de WordPress (`gestion-reservas`)

El plugin original de WordPress operaba como un monolito desacoplado en PHP con **3 Custom Post Types (CPT)** y **3 aplicaciones frontend**:

### Modelos de Datos (CPT + ACF + Tabla SQL)
1. **`servicio`**: Título, descripción (`post_content`), `precio`, `duracion` (min), `capacidad`, `sesiones`.
2. **`reserva`**: `cliente`, `email_cliente`, `fecha`, `hora`, `hora_fin`, `servicio`, `paquete_id_usado`, `token_cancelacion`. Estados: `pending` (esperando pago MP), `publish` (confirmado), `trash` (cancelado).
3. **`paquete_cliente` (Billetera)**: `user_id_vinculado`, `servicio_vinculado`, `sesiones_totales`, `sesiones_restantes`, `fecha_compra`, `estado` (`activo`, `agotado`, `vencido`, `pendiente`). Vencimiento fijo a **30 días** desde `fecha_compra`.
4. **Tabla custom `wp_sr_clientes_whatsapp`**: `telefono`, `nombre`, `ultima_visita`, `ultimo_mensaje_enviado`, `historial_servicios` (JSON) para el bot y campañas de recuperación.
5. **Configuración global (`wp_options` + ACF Post ID 2)**: Horarios de lunes a domingo (`status`, apertura, cierre, inicio break, fin break), credenciales de Google Service Account + Calendar ID, Access Token de Mercado Pago, **switch global `sr_mp_enabled`**, opciones dinámicas de paquetes/descuentos (`sr_package_config`), paleta/fuentes en vivo (`sr_theme_config`), y credenciales + prompts del Bot WhatsApp/Gemini.

### Las 3 Apps de WordPress
1. **App de Reservas (`app-reservas`) — Embudo público:**
   - Login obligatorio con **Google OAuth2** (creaba usuario en WP si no existía y devolvía créditos activos).
   - Selección de servicio (con buscador TomSelect), fecha (Flatpickr bloqueando domingos), y horarios libres calculados contra **horarios semanales + breaks + Google Calendar FreeBusy**.
   - Al confirmar:
     - Si el cliente tenía créditos activos para ese servicio, preguntaba si quería usar 1 crédito (consumiendo el paquete más antiguo primero y validando que no superara 30 días).
     - Si NO usaba crédito y **Mercado Pago estaba ON**, creaba la reserva en `pending` y redirigía a Mercado Pago (`init_point`). El webhook confirmaba la reserva (`publish`) e insertaba el evento en Google Calendar.
     - Si **Mercado Pago estaba OFF**, confirmaba la reserva directamente sin cobro (`method: 'free'`) y la agendaba en Calendar.
2. **App Cliente (`app-cliente`) — Mi Cuenta:**
   - **Billetera:** Tarjetas de paquetes con barra de progreso, fechas de compra/vencimiento y modal de **"Reserva Rápida con este crédito"**.
   - **Tienda de Paquetes:** Selector de servicio + cantidad de sesiones con descuento dinámico en vivo y pago por Mercado Pago (o acreditación inmediata si MP estaba desactivado).
   - **Mis Próximos Turnos:** Botones **Modificar** y **Cancelar**, estrictamente gobernados por la **regla de 24 horas de anticipación** (con reintegro automático de 1 sesión al paquete al cancelar y reactivación si estaba `agotado`).
3. **App Negocio (`app-negocio`) — Panel Admin:**
   - **Hoy:** Listado de turnos del día + **Switch Toggle de Mercado Pago** visible en el encabezado.
   - **Todos los Turnos:** Tabla con buscador por cliente/email + filtro de fecha **Desde / Hasta / Hoy / Limpiar**, edición y cancelación.
   - **Carga Manual:** Creación y edición de turnos manuales (sincronizando con Google Calendar).
   - **Servicios + Reglas de Paquetes:** CRUD de servicios (nombre, descripción, precio, duración) + tabla dinámica de opciones de sesiones/descuentos.
   - **Paquetes / Créditos (Vista Global):** 5 KPIs (`Total`, `Activos`, `Agotados`, `Vencidos`, `Sesiones Pendientes`), filtros por estado, tabla global de todos los paquetes y formulario de asignación manual buscando usuarios por nombre/email.
   - **Horarios:** Grilla Lunes a Domingo con switch activo/inactivo, apertura, cierre, break inicio y break fin.
   - **Diseño:** Editor en vivo de colores y tipografías (CSS custom properties).
   - **Bot WhatsApp + Crons:** Configuración de Gemini API Key, WhatsApp Token/Phone ID, switch de crons, Prompt de Personalidad, Prompt de Recuperación y 2 tareas programadas:
     - **09:00 AM:** Recordatorios por WhatsApp de los turnos de mañana.
     - **10:00 AM:** Recuperación con Gemini IA para clientes sin visitas en >30 días (y sin mensajes en últimos 15 días).

---

## 3. Matriz Comparativa: WordPress vs. FireSeed Estética

| Módulo / Funcionalidad | WordPress (`gestion-reservas`) | FireSeed (Violett Estética Actual) | Estado |
| :--- | :--- | :--- | :---: |
| **Catálogo de Servicios (Backend)** | CPT `servicio` (título, descripción, precio, duración) | `ServicioEstetica` (nombre, descripción, duración, precio, imagen, `is_active`) | ✅ Superado |
| **ABM de Servicios (Admin UI)** | Nombre, descripción, precio, duración | `ServiciosAdmin.tsx`: solo nombre, precio y duración (faltan descripción, imagen y switch activo) | ⚠️ Parcial |
| **Horarios de Atención + Breaks** | Lunes a Domingo con activo, apertura, cierre, break inicio/fin | `DisponibilidadDia` + `EsteticaAdminHorarios.tsx` (idéntico y más limpio) | ✅ Completo |
| **Cálculo de Disponibilidad** | Horarios + Breaks + Google FreeBusy (en JS cliente) | `get_disponibilidad` en backend: Horarios + Breaks + BD local + Google FreeBusy (falta filtrar horas pasadas de hoy) | ⚠️ Parcial |
| **Sync Google Calendar (Negocio)** | Solo `insert` (al cancelar o modificar dejaba eventos huérfanos) | `google_calendar_service.py`: **Create + Patch + Delete + FreeBusy** con `google_event_id` (pero `calendar_id` apunta a email de dev y `google_key.pem` está en el repo) | ⚠️ Superado (ajustar prod) |
| **Agregar a Calendar del Cliente** | OAuth2 con permiso de escritura en Calendar del usuario | Botón profundo `Añadir a mi Google Calendar` sin fricción OAuth en Paso 4 | ✅ Superado |
| **Autenticación Clientes** | Google OAuth2 (1-click) | Email + Contraseña + Registro completo + Recupero por mail. **Falta botón Google Login** (aunque `google_login: true` en config) | ⚠️ Parcial |
| **Embudo de Reserva (Cliente)** | 4 pasos + pago directo MP / crédito / sin cobro | 3 pasos + confirmación con `fireseed-ui` mobile-first. **Solo permite reservar si ya tiene créditos** (bloquea sesión única sin paquete) | ⚠️ Parcial |
| **Tienda de Paquetes + Descuentos** | Selector servicio/sesiones + cálculo % OFF + MP | `TiendaPaquetes.tsx` + `ReglasAdmin.tsx` + Modal Transferencia Alias + MP. **Falta `plugin_config.pagos` en JSON y `notification_url` en MP** | ⚠️ Parcial (Bug P0) |
| **Switch Activar/Desactivar Mercado Pago** | Toggle en vivo en header de Admin (`sr_mp_enabled`) | Hardcodeado en `client-config.json` (ni siquiera existe el bloque en `config_estetica/client-config.json`), sin UI en Admin | ❌ Faltante |
| **Billetera Cliente (Mi Cuenta)** | Tarjetas con progreso, vencimiento, reserva rápida | `ClientDashboard.tsx`: tarjetas, progreso, acceso directo `Agendar turno` preseleccionando el servicio | ✅ Superado |
| **Regla de 24hs (Cancelar / Reprogramar)** | Estricta en frontend y backend (`< 24hs` bloqueado) | **No implementada en `estetica_agenda`**: cliente puede cancelar/reprogramar 1 min antes y recupera el crédito | ❌ Faltante (P1) |
| **Vencimiento Automático de Paquetes** | WP-Cron diario (30 días) + chequeo al reservar | **No implementado**: ni cron ni filtro `fecha_vencimiento >= hoy` al descontar crédito. Inconsistencia 30 vs 90 días | ❌ Faltante (P1) |
| **Agenda Admin (Día + Todos + Manual)** | Hoy + Todos (con filtro Desde/Hasta) + Carga manual + Editar | `EsteticaAgendaAdmin.tsx`: KPIs del día, Asistió/Ausente, Reprogramar, Cancelar con devolución opcional, WhatsApp directo, Manual con sugerencia de slots. Falta filtro de rango de fechas (`Desde`/`Hasta`) | ✅ Superado (menor) |
| **Gestión Global de Paquetes Admin** | Vista dedicada con 5 KPIs, filtros de estado y asignación rápida | Solo existe edición por paciente en `EditStudentModal.tsx` — **y actualmente crashea por funciones faltantes (`handleAddBilletera`)** | 🔴 Roto / Parcial |
| **Notificaciones (WhatsApp, Email, WebPush)** | WhatsApp básico al confirmar / crons | Plantillas HTML creadas, plugins activos, **pero `estetica_agenda` NO dispara hooks y `whatsapp_service.py` es un stub sin envío real** | 🔴 Roto (P0) |
| **Bot WhatsApp IA + Recordatorios + Recuperación** | Webhook Meta + Gemini + Cron 09:00 + Cron 10:00 (>30 días) | No activado en Estética (Pilates tiene LangGraph avanzado en `plugins/asistente`, pero no adaptado a modelos de Estética) | ❌ Faltante (P2) |
| **Analítica / Métricas Admin** | No existía (solo KPIs de paquetes) | Plugin `analitica` activo, pero **consulta modelos de Pilates (`Reserva`/`Suscripcion`)**, no `ReservaEstetica`/`BilleteraCliente` | ⚠️ Desconectado |
| **Configuración del Negocio Admin** | Horarios, MP Toggle, Diseño, Bot WPP | `ConfiguracionAdmin.tsx` muestra textos/campos de **Pilates** (Ramos Mejía, `VIOLETT.PILATES`, camillas) | ⚠️ Acoplado a Pilates |
| **Reseñas de Clientes** | No existía | Cliente tiene `ResenasClient.tsx`, pero `pluginLoader.estetica.tsx` excluye la vista admin de reseñas | ⚠️ Parcial |
| **Editor de Tema en Vivo (Colores/Fuentes)** | Panel "Diseño" en Admin | Reemplazado por `client-config.json` + Design System `fireseed-ui` (mejor consistencia de marca) | ✅ Decisión de diseño |

---

## 4. Detalle de Brechas y Problemas Detectados (Priorizados)

### 🔴 Prioridad P0 — Bloqueantes para Producción (Arreglar primero)

#### 1. Crash fatal al acreditar o modificar sesiones de un paciente desde el Admin
- **Archivo:** `engine/frontend/src/pages/admin/components/EditStudentModal.tsx` (líneas `654`, `667`, `669`).
- **Problema:** La pestaña de Billeteras en la ficha del paciente invoca `handleAddBilletera` y `handleUpdateBilletera`, pero **ambas funciones no están definidas en el archivo**. Al intentar acreditar sesiones a un paciente (por ejemplo, luego de recibir una transferencia por Alias), la app lanza un `ReferenceError` y rompe la pantalla.
- **Acción requerida:** Implementar `handleAddBilletera` (POST `/billeteras/` con cálculo de `fecha_vencimiento`) y `handleUpdateBilletera` (PATCH `/billeteras/{id}/`), recargando estado y mostrando feedback con `toast`.

#### 2. Checkout de Pagos y Webhook de Mercado Pago rotos/incompletos en Estética
- **Archivos:** `config_estetica/client-config.json`, `engine/plugins/pagos/backend/views.py`, `engine/plugins/pagos/backend/views_webhooks.py`, `engine/plugins/estetica_agenda/frontend/views/ClientDashboard.tsx`.
- **Problemas encontrados:**
  1. `config_estetica/client-config.json` **no contiene el bloque `plugin_config.pagos`** (`metodo_activo`, `alias_info` con alias/CBU/titular, `mercadopago`). Por eso el modal de transferencia muestra `"Consultar por WhatsApp"`.
  2. En `pagos/backend/views.py` (líneas `97-101`), `back_urls` arma `config.get('domain') + "/mi-cuenta?payment=success"` resultando en `"estetica.violett.com.ar/mi-cuenta..."` (**sin protocolo `https://` y sin la subruta `/estetica/app`**). Mercado Pago rechaza `auto_return: "approved"` si `back_urls.success` no es una URL `https://` válida.
  3. En `pagos/backend/views.py`, la preferencia **no incluye `notification_url`**, por lo que Mercado Pago nunca notifica a `/estetica/api/pagos/webhook/` para acreditar automáticamente el paquete en `BilleteraCliente`.
  4. Al volver de Mercado Pago con `?payment=success|failure|pending`, `ClientDashboard.tsx` no lee el query param para mostrar confirmación o error al paciente.

#### 3. Notificaciones desconectadas (WhatsApp en modo stub, sin Emails ni WebPush)
- **Archivos:** `engine/plugins/estetica_agenda/backend/whatsapp_service.py`, `engine/plugins/estetica_agenda/backend/views.py`, `engine/plugins/comunicaciones/backend/hooks.py`, `engine/plugins/webpush/backend/hooks.py`.
- **Problemas encontrados:**
  1. `estetica_agenda/backend/whatsapp_service.py` (línea `18`) literalmente tiene `# Real send omitted for brevity` y solo hace `print()` en consola — **nunca envía mensajes a la API de Meta**, ignorando el cliente real ya existente en `plugins/comunicaciones/backend/whatsapp_service.py`.
  2. `ReservaEsteticaViewSet` (`perform_create`, `cancelar`, `reprogramar`) **no dispara hooks en `registry`** ni envía correos usando las plantillas que ya existen en `plantillas_correos/estetica/emails/` (`booking_confirmation.html`, `booking_cancellation.html`, `plan_assigned.html`).
  3. Tampoco dispara notificaciones **WebPush** al crear, reprogramar o cancelar un turno de Estética.

#### 4. Seguridad y Configuración de Google Calendar en Producción
- **Archivos:** `engine/plugins/estetica_agenda/backend/google_service_account.json`, `google_key.pem`, `google_calendar_service.py`.
- **Problemas encontrados:**
  1. `google_service_account.json` y `DEFAULT_CALENDAR_ID` apuntan a `alexxaguero@gmail.com` en lugar del calendario real de **Violett Estética / Débora Zárate**.
  2. El archivo de clave privada `google_key.pem` está almacenado dentro del árbol de código fuente. Debe moverse a variables de entorno (`GOOGLE_SERVICE_ACCOUNT_PRIVATE_KEY`, `GOOGLE_CALENDAR_ID`) o volumen seguro excluido de Git.

---

### 🟠 Prioridad P1 — Reglas de Negocio de WordPress Faltantes

#### 5. Regla de 24 horas para Cancelar y Reprogramar turnos (Cliente)
- **En WordPress:** `cancelar_reserva_callback` y `modificar_reserva_callback` bloqueaban al cliente con error 400 si faltaban menos de 24 horas (`Solo con 24hs de anticipacion se puede modificar o cancelar un turno`).
- **En FireSeed:** `estetica_agenda/backend/views.py` (`cancelar` y `reprogramar`) no valida la antelación para usuarios con rol `CLIENTE`.
- **Acción requerida:** Para `request.user.rol != 'ADMIN'`, leer `horas_limite_cancelacion` (default `24`) desde `client-config.json` y bloquear cancelación/reprogramación (o exigir confirmación de pérdida de sesión según la política comercial que defina Débora), manteniendo libertad total para `ADMIN`.

#### 6. Vencimiento Real de Billeteras (Runtime + Cron Diario)
- **En WordPress:** Los paquetes vencían a los **30 días**, verificados tanto en un Cron diario (`sr_verificar_vencimiento_paquetes`) como en el instante de reservar.
- **En FireSeed:**
  - `estetica_paquetes/backend/hooks.py` usa `duracion_dias = 90` hardcodeado (hay que confirmar con el negocio si Estética usa **30, 60 o 90 días** y hacerlo configurable).
  - `ReservaEsteticaViewSet.perform_create` NO filtra `fecha_vencimiento__gte=timezone.localdate()`, por lo que un paquete vencido sigue dejando reservar eternamente.
  - No existe management command / cron diario que marque como `VENCIDO` los registros expirados de `BilleteraCliente`.

#### 7. Reserva Directa de Sesión Única y Toggle de Cobro (MP / Alias / Sin Cobro)
- **En WordPress:** Un paciente nuevo sin créditos podía completar el embudo eligiendo día/hora y pagar esa sesión individual en el paso final (o confirmar directo sin pago si el dueño apagaba el toggle `sr_mp_enabled`).
- **En FireSeed:** El Paso 3 de `BookingFunnel.tsx` bloquea al paciente sin créditos y lo manda a `/tienda`, perdiendo la fecha y hora que acaba de elegir. Además, no existe un interruptor en el panel Admin para alternar entre **Mercado Pago**, **Transferencia por Alias** o **Reserva sin cobro online**.
- **Acción requerida:** Evaluar con Débora si se mantiene el modelo "Primero comprar paquete/sesión en Tienda -> Luego agendar" o si agregamos botón directo en Paso 3 ("Pagar 1 sesión y confirmar turno" / reservar sin cobro cuando el cobro online esté desactivado) + selector de método de pago desde el panel Admin.

#### 8. Filtrar horarios pasados cuando se consulta disponibilidad de HOY
- **Archivo:** `engine/plugins/estetica_agenda/backend/views.py` (`get_disponibilidad`, líneas `308-340`).
- **Problema:** Si hoy son las 16:00 y la paciente toca el día de hoy en el calendario, la API devuelve horarios de la mañana (09:00, 10:00...) que ya pasaron.
- **Acción requerida:** Si `fecha == timezone.localdate()`, descartar todo `current_time <= timezone.localtime() + margen_anticipacion` (ej. +30 o +60 minutos) y devolver `[]` si `fecha < today`.

#### 9. Vista Global de Billeteras / Paquetes Vendidos en el Admin
- **En WordPress:** Existía `section-paquetes` con KPIs globales (`Total`, `Activos`, `Agotados`, `Vencidos`, `Sesiones Pendientes`), tabla filtrable por estado y buscador rápido para asignar créditos sin entrar paciente por paciente.
- **En FireSeed:** `/admin/paquetes` (`ReglasAdmin.tsx`) solo administra descuentos (`ReglaPaquete`).
- **Acción requerida:** Agregar una segunda pestaña en `/admin/paquetes` (ej. **"Billeteras de Pacientes"** + **"Reglas de Descuento"**) reutilizando `/billeteras/` para replicar los KPIs, filtros por estado y asignación rápida que tenía WordPress.

---

### 🟡 Prioridad P2 — Mejoras de Paridad y Desacople de Pilates

#### 10. Botón de Login con Google (OAuth2)
- `config_estetica/client-config.json` declara `"google_login": true`, pero `LoginPlugin.tsx` todavía no integra Google Identity Services. En WordPress el acceso 1-click con Google reducía mucho la fricción para clientes de estética.
- **Recomendación:** Mantener Email/Contraseña (útil para todos) y sumar opcionalmente el botón "Continuar con Google" en `LoginPlugin.tsx` (protegido por `config.features.google_login`).

#### 11. Completar formulario de `ServiciosAdmin.tsx`
- Agregar al CRUD de servicios los campos que ya soporta el modelo `ServicioEstetica`:
  - `descripcion` (textarea — hoy se muestra en las tarjetas del cliente pero no se puede cargar desde el Admin).
  - `is_active` (switch para pausar un tratamiento sin borrarlo y romper historial).
  - `imagen` (opcional, subida multipart).

#### 12. Filtro de rango de fechas (`Desde` / `Hasta`) en `EsteticaAgendaAdmin.tsx`
- En la pestaña **"Todos los Turnos"**, sumar inputs `Desde` y `Hasta` (como en WordPress) además de los filtros ya existentes por paciente, tratamiento y estado.

#### 13. Adaptar el plugin `analitica` para Violett Estética
- **Archivo:** `engine/plugins/analitica/backend/views.py`.
- **Problema:** Hoy consulta exclusivamente `core.models.Reserva` y `plugins.membresias.backend.models.Suscripcion` (Pilates). En la instancia de Estética el dashboard de Estadísticas muestra valores en cero o irrelevantes.
- **Acción requerida:** Detectar si `estetica_agenda` / `estetica_paquetes` están activos (sin romper Pilates) y calcular las métricas a partir de `ReservaEstetica` (asistencias, ausencias, cancelaciones, tratamientos más pedidos) y `BilleteraCliente` (paquetes vendidos y facturación estimada).

#### 14. Adaptar `ConfiguracionAdmin.tsx` cuando `isEstetica === true`
- **Archivo:** `engine/frontend/src/pages/admin/ConfiguracionAdmin.tsx`.
- **Problema:** Muestra dirección por defecto de Ramos Mejía, alias `VIOLETT.PILATES`, "Cupo Máximo por Camilla", "alumna" y "clase".
- **Acción requerida:** Usar condicional `isEstetica` (cumpliendo `.agents/rules/aislamiento_marcas.md`) para mostrar configuración propia de Estética: dirección San Justo, Alias/CBU/Titular de Estética, **Toggle de Método de Pago (`alias` / `mercadopago` / `sin_cobro`)**, días de vigencia de paquetes y horas límite de cancelación.

#### 15. Bot de WhatsApp IA + Recordatorios (09:00) + Recuperación (>30 días)
- **En WordPress:** Existía un prototipo funcional con Webhook Meta + Gemini + 2 crons diarios (recordatorio 24hs antes a las 09:00 y mensaje personalizado de recuperación con IA a las 10:00 para pacientes ausentes >30 días).
- **En FireSeed:** Ya existe un motor de IA muy superior (`engine/plugins/asistente` con LangGraph) funcionando en Pilates, pero **no está activado ni conectado a Estética**.
- **Acción requerida (Fase 2):**
  1. Crear management commands ligeros en `estetica_agenda` para **Recordatorios diarios de turnos de mañana (09:00)** y **Alerta/Recuperación de pacientes sin visitas hace >30 días (10:00)** usando el cliente real de `comunicaciones/whatsapp_service.py`.
  2. Si Débora quiere atención automática por WhatsApp en Estética, crear tools dedicadas para Estética (`estetica_servicios`, `estetica_agenda`, `estetica_paquetes`) manteniendo aislamiento total con Pilates.

#### 16. Habilitar vista Admin de Reseñas en `pluginLoader.estetica.tsx`
- `config_estetica/client-config.json` incluye `"resenas"` y el portal cliente muestra la pestaña **Reseñas** (`ResenasClient.tsx`), pero `engine/frontend/src/core/pluginLoader.estetica.tsx` no incluye `'@plugins/resenas/frontend/routes.tsx'` en el `import.meta.glob`, impidiendo que el Admin modere/lea las reseñas de Estética.

---

## 5. Lo que FireSeed YA Superó Frente a WordPress

Para dimensionar el avance real, estas capacidades **ya están mejor resueltas en FireSeed que en WordPress**:

1. **Google Calendar con Ciclo de Vida Completo:** WordPress solo insertaba eventos (dejando eventos viejos huérfanos al cancelar o reprogramar). FireSeed guarda `google_event_id` y ejecuta `insert`, `patch` y `delete` en tiempo real + lectura `FreeBusy`.
2. **Control de Asistencia Real:** Estados `CONFIRMADA`, `ASISTIO`, `NO_ASISTIO` y `CANCELADA` con KPIs diarios en `EsteticaAgendaAdmin.tsx`, inexistentes en WordPress.
3. **Flujo de Transferencia Bancaria (Alias/CBU) + Comprobante por WhatsApp:** Integrado de forma nativa en `TiendaPaquetes.tsx`, algo que WordPress no tenía.
4. **Arquitectura y Seguridad:** Autenticación con JWT en cookies `HttpOnly` (vs. tokens planos en querystring `?violett_token=` en WP), PostgreSQL dedicado aislado de Pilates, validaciones de solapamiento en backend (no solo en JS del navegador).
5. **Experiencia Mobile-First & PWA (`fireseed-ui`):** Navegación inferior nativa, calendario embebido inline sin cortes en iPhone SE (375px), animaciones con Framer Motion, feedback háptico y prompt de instalación PWA.
6. **Historial Completo de Turnos para el Paciente:** En `ClientDashboard.tsx` el paciente ve tanto próximos turnos como historial pasado (asistencias/cancelaciones), mientras WP solo mostraba futuros.
7. **Ficha de Paciente y Backup de BD:** Directorio de pacientes con datos de salud/contacto de emergencia y botón de descarga de backup de BD desde el panel Admin.

---

## 6. Plan de Acción Recomendado (Roadmap de Cierre)

### Fase 1 — Lanzamiento Seguro (Críticos P0 + P1 esenciales)
1. Arreglar `handleAddBilletera` y `handleUpdateBilletera` en `EditStudentModal.tsx`.
2. Configurar `plugin_config.pagos` en `config_estetica/client-config.json`, corregir `back_urls` (`https://`) + `notification_url` en `pagos/backend/views.py` y manejar `?payment=...` en `ClientDashboard.tsx`.
3. Conectar `estetica_agenda` con envíos reales de **Email** (`plantillas_correos/estetica/`), **WhatsApp** (`comunicaciones/whatsapp_service.py`) y **WebPush**.
4. Mover credenciales de Google Calendar a `.env` y configurar el `GOOGLE_CALENDAR_ID` real de Violett Estética.
5. Implementar regla de **24hs** en `cancelar`/`reprogramar`, **validación + cron de vencimiento de billeteras**, y **filtro de horarios pasados de hoy** en `get_disponibilidad`.

### Fase 2 — Paridad Operativa Completa (P1 + P2)
6. Agregar pestaña de **Billeteras Globales + KPIs** en `/admin/paquetes` (junto a Reglas de Descuento).
7. Completar `ServiciosAdmin.tsx` (descripción + switch activo + imagen) y agregar filtro de fechas `Desde`/`Hasta` en `EsteticaAgendaAdmin.tsx`.
8. Adaptar `ConfiguracionAdmin.tsx` (modo Estética con toggle MP/Alias/Sin cobro, dirección San Justo, días de vencimiento) y habilitar Reseñas Admin en `pluginLoader.estetica.tsx`.
9. Definir flujo de **reserva directa sin paquete previo** en `BookingFunnel.tsx` (si el negocio desea cobrar sesión única en el paso 3 o permitir reservas sin cobro cuando el toggle MP esté apagado).
10. Adaptar `analitica/backend/views.py` para reportar métricas reales de Estética.

### Fase 3 — Automatización y Crecimiento (P2)
11. Implementar crons diarios de **Recordatorios (09:00)** y **Recuperación de pacientes inactivos >30 días (10:00)** por WhatsApp.
12. Sumar botón **Iniciar sesión con Google** en `LoginPlugin.tsx` si se desea paridad de acceso 1-click.
13. Evaluar activación del **Asistente IA de WhatsApp (LangGraph)** adaptado a Estética.

---

## 7. Registro de Ejecución (Actualización Post-Implementación — 01/12/2026)

Se completaron **Fase 1, Fase 2 y los Crons de Fase 3**, manteniendo aislamiento total con Violett Pilates y verificando 14/14 tests de backend + compilación limpia de ambos frontends:

- [x] **P0 — `EditStudentModal.tsx`:** Implementadas `handleAddBilletera` y `handleUpdateBilletera` (se eliminó el crash fatal).
- [x] **P0 — Pagos y Multi-Tenant Config:** Agregado `plugin_config` completo en `config_estetica/client-config.json`; corregido `ConfiguracionView` para no cruzar configs Pilates/Estética; corregidos `back_urls` (`https://`) y `notification_url` en `pagos/backend/views.py` + soporte para modo `sin_cobro` y pago directo de 1 sesión (`servicio_turno`) en `views_webhooks.py` + `estetica_agenda/backend/hooks.py`.
- [x] **P0 — Notificaciones Reales:** Creado `estetica_agenda/backend/notifications.py` (Email transaccional + WhatsApp real vía `comunicaciones` + WebPush) y actualizadas las plantillas HTML exclusivas de `plantillas_correos/estetica/emails/`.
- [x] **P0 — Google Calendar:** Priorizadas variables de entorno y `plugin_config.estetica.google_calendar_id` en `google_calendar_service.py`.
- [x] **P1 — Regla de 24hs:** Enforced en `cancelar` y `reprogramar` de `estetica_agenda/backend/views.py` (con bypass para Admin) y feedback en `ClientDashboard.tsx`.
- [x] **P1 — Vencimiento Real de Billeteras:** Validación automática en `perform_create` y `BilleteraClienteViewSet`, duración configurable (`duracion_paquete_dias`, default 30 días), más management command `vencer_billeteras_estetica`.
- [x] **P1 — Disponibilidad de Hoy:** `get_disponibilidad` filtra fechas pasadas y horarios pasados del día actual según `margen_reserva_minutos`.
- [x] **P1 — Vista Global de Billeteras Admin:** `ReglasAdmin.tsx` ahora incluye pestaña **Billeteras de Pacientes** con 5 KPIs, filtros, ajuste de saldo `+/-` y asignación rápida + pestaña **Reglas de Descuento**.
- [x] **P1 — Toggle de Cobro y Reserva Directa:** `ConfiguracionAdmin.tsx` (modo `isEstetica`) permite cambiar entre `alias`, `mercadopago` y `sin_cobro` y editar Alias/CBU/Titular y reglas; `BookingFunnel.tsx` y `TiendaPaquetes.tsx` respetan los 3 modos.
- [x] **P2 — Mejoras Admin y Analítica:** `ServiciosAdmin.tsx` completo (`descripcion`, `is_active`, `imagen`), filtros `Desde`/`Hasta` en `EsteticaAgendaAdmin.tsx`, Reseñas Admin habilitado en `pluginLoader.estetica.tsx`, y `analitica/backend/views.py` adaptado a `ReservaEstetica` + `BilleteraCliente`.
- [x] **P2 — Crons WhatsApp Estética:** Creados `recordatorios_estetica_whatsapp` (09:00) y `recuperar_pacientes_inactivos` (10:00, >30 días).

**Pendientes opcionales (según decisión comercial):**
- [ ] Botón OAuth **"Continuar con Google"** en `LoginPlugin.tsx` (si se desea login 1-click adicional al Email/Contraseña).
- [ ] Activación del **Asistente IA de WhatsApp (LangGraph)** con tools específicas para Estética.
- [ ] Configurar en producción (`.env` del VPS) el `GOOGLE_CALENDAR_ID` oficial de Violett Estética y remover `google_key.pem` del árbol local una vez cargado en variables de entorno.

