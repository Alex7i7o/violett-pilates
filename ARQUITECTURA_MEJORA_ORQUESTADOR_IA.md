# 🧠 Auditoría y Plan de Arquitectura: Cómo hacer que el Bot de Violett Pilates sea realmente Inteligente (sin disparar el gasto de tokens)

**Fecha:** 01 de Diciembre de 2026  
**Alcance:** Análisis forense de los fallos recientes en WhatsApp + Evaluación de tu idea de *Orquestador Planificador* + Diseño de nueva arquitectura de bajo consumo de tokens.

---

## 1. Veredicto Directo sobre tu Intuición

> *"Lo primero que debería hacer el orquestador es entender las acciones que pide el dueño o el cliente... hacer la lista de tareas y después pasarla a la IA para su realización."*

**Tenés 100% de razón.** Lo que intuiste empíricamente al usar el bot tiene nombre oficial en ingeniería de agentes de IA modernos: se llama patrón **Plan-and-Execute (Orquestador Planificador + Ejecutor)** con **Salida Estructurada (JSON)**.

Y lo más paradójico que descubrimos al auditar el código real es esto:
1. **Hoy NO tenés un orquestador con IA para la dueña (ni para tareas compuestas).** El archivo [router.py](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/agents/router.py) ni siquiera lee el mensaje de Deby: hace un `if rol == 'DUENA': return 'agente_direccion'` y luego [direccion_agent.py](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/agents/direccion_agent.py) elige qué herramientas activar usando **palabras clave (`if 'plan' in msg`)**.
2. **Tu propuesta no solo lo vuelve mucho más inteligente, sino que GASTA MENOS TOKENS que el sistema actual** (entre un **55% y 70% menos** en órdenes complejas), porque dejás de enviarle un prompt gigante con 18–25 herramientas en cada turno.

---

## 2. Autopsia Forense: Por qué el Bot pareció "Tonto" en tus Últimas Conversaciones

Al cruzar el historial que compartiste con la captura de la *Bitácora Centinela* y el código fuente, encontramos **5 causas raíz exactas** (ninguna es "culpa de la IA", todas son bugs de arquitectura/código):

### 🔴 Fallo #1: El error `404` de `llama-3.3-70b-versatile` activó el "Simulador de Regex" y convirtió el día `01/12` en las `13:00 hs`
* **Qué pasó el 01/12 a las 09:16:** Deby escribió: `Martes 01/12 19hs anotar a luz dobias`. El bot respondió: *"No encontré una clase programada exactamente a las 13:00 hs para el 01/12/2026"*.
* **Por qué pasó (prueba en tu captura):**
  1. A las `09:17:26`, `orquestador_langgraph` falló con:
     `Error code: 404 - The model 'llama-3.3-70b-versatile' does not exist or you do not have access to it.` (configurado en [base.py](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/agents/base.py#L71) y [base.py](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/agents/base.py#L169)).
  2. Cuando el grafo falla, [runner.py](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/graph/runner.py#L496) desvía silenciosamente el mensaje a `_ejecutar_modo_simulacion()` (un archivo de ~1.000 líneas de `if` y expresiones regulares sin IA).
  3. En [runner.py línea 1092](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/graph/runner.py#L1092), el simulador busca la hora con `re.search(r'(\d{1,2}...)', msg_low)`. El primer número de `"martes 01/12 19hs"` fue **`01`** (el día del mes), y `normalizar_hora_str("01")` lo transformó en **`13:00 hs`** (1 PM).

### 🔴 Fallo #2: Pedido compuesto destruido por Regex + HITL sin memoria de tareas (`Nelda y Sol`)
* **Qué pasó el 30/11 a las 09:54:** Deby escribió: `Quiero activarle el plan de 12 clases a partir de hoy 8am a nelda nelda y sol`.
  1. En el simulador ([runner.py línea 938](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/graph/runner.py#L938)), el verbo **`activar`** no estaba en la lista `es_orden_plan`.
  2. Como el mensaje tenía `"plan"` y `"de"` (`plan de 12 clases`), cayó por error en **`es_consulta_ficha`** ([línea 1010](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/graph/runner.py#L1010)).
  3. Como el regex no supo separar dos nombres, mandó **la oración completa** como nombre a buscar: `'Quiero activarle el plan de 12 clases a partir de hoy 8am a nelda nelda y sol'`.
  4. Al devolver opciones, el sistema HITL guardó solo `tipo='consultar_ficha'`, **borrando de la memoria** que Deby quería activar planes de 12 clases y agendar a las 8am.
  5. Cuando Deby contestó `Sol schenone`, HITL interceptó la respuesta **antes de pasarla a la IA** y solo mostró la ficha de Sol.
  6. Recién cuando Deby dijo `Y nelda nelda` (sin HITL activo), el mensaje llegó al LLM real y **resolvió las 6 acciones juntas en un solo turno** (2 planes + 2 reservas + consultas). **Moraleja:** la IA real SÍ pudo hacerlo; lo que falló fue la capa previa de reglas/HITL y la caída de modelos.

### 🔴 Fallo #3: Ventana de memoria contaminada por alertas duplicadas
* **Qué pasa todas las mañanas a las 09:15:** En [notificar_clases_una_alumna.py](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/management/commands/notificar_clases_una_alumna.py#L95-L104), el comando registra el mensaje saliente **dos veces seguidas** en la base de datos: primero con `_registrar_log_saliente(...)` y 3 líneas después con `MensajeWhatsAppLog.objects.create(...)`.
* **Impacto oculto en la inteligencia del bot:** En [runner.py línea 338](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/graph/runner.py#L338), el bot solo lee los **últimos 6 mensajes** del historial. Esas 2 copias de la alerta de 09:15 (sumadas al resumen nocturno y propuestas de cancelación) **expulsan los mensajes reales de la conversación** fuera de la memoria del LLM y queman tokens inútiles.

### 🔴 Fallo #4: Prompt gigante y desordenado en `agente_direccion` ("Lost in the Middle")
* [direccion_agent.py](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/plugins/asistente/backend/agents/direccion_agent.py) tiene **42 herramientas** y un `SYSTEM_PROMPT_DIRECCION` de casi **200 líneas** (incluso con reglas numeradas fuera de orden: `1, 2, 11, 10, 12, 13, 3, 4, 5, 9, 8, 6, 7, 14`) más `FORMATO_WHATSAPP_RULES`.
* Cuando el sub-router por keywords detecta una frase como *"activar plan y anotar"*, enlaza **~20 herramientas a la vez**.
* Eso envía **~6.000 a 7.500 tokens de entrada POR CADA ITERACIÓN** del bucle de herramientas. Un pedido con 2 pasos consume fácilmente **15.000+ tokens**, satura límites de cuota gratuita y hace que los modelos chicos se distraigan o alucinen parámetros.

### 🔴 Fallo #5: Spam de auto-notificaciones cuando opera la propia dueña
* Cuando Deby activó el plan y agendó a Nelda y Sol el 30/11 a las 09:55, el sistema le disparó **4 mensajes automáticos `Aviso Dirección`** sobre acciones que **ella misma acababa de pedir hace 2 segundos** (y además ambos avisos de reserva dijeron `"2 libres"` por lectura previa a la segunda confirmación).

---

## 3. Cómo Funciona Hoy vs. Nueva Arquitectura Propuesta

### Arquitectura Actual (Frágil y Costosa en Tokens)
```mermaid
flowchart TD
    U["Mensaje de WhatsApp (Deby o Alumna)"] --> HITL["HITL Regex (solo recuerda 1 acción simple)"]
    HITL -->|No coincide| R["Router por Keywords (ignora mensaje si es DUENA)"]
    R --> SR["Sub-Router por Keywords (enlaza 15-25 tools)"]
    SR --> LLM["LLM con Prompt Gigante (~7.000 tokens/turno)"]
    LLM -->|Si falla 404 / 429| SIM["Simulador Regex 1.000 líneas (confunde 01/12 con 13:00 hs)"]
    LLM -->|OK| T["Ejecuta Tools a ciegas sin checklist"]
```

### Arquitectura Propuesta: Orquestador Planificador Ligero (Plan-and-Execute)
```mermaid
flowchart TD
    U["Mensaje de WhatsApp"] --> FP{"¿Comando atómico cerrado?\n(Hola / CANCELAR / MANTENER / CONFIRMAR)"}
    FP -->|Sí (0 tokens)| EXEC_FAST["Ejecución Directa Determinística"]
    FP -->|No| PLAN["🧠 NODO 1: Orquestador Planificador\n(Modelo ultra-barato: gemini-2.5-flash-lite)\nSalida JSON estricta: Intención + Entidades + Lista de Tareas"]
    PLAN --> STATE["Guarda Checklist de Tareas en AgentState\n(y en metadata si queda algo pendiente)"]
    STATE --> FILTER["Carga SOLO las 2 a 4 Tools exactas\nrequeridas por la Checklist"]
    FILTER --> EXEC["⚙️ NODO 2: Agente Ejecutor\n(Prompt corto + Checklist + 2-4 Tools)"]
    EXEC --> TOOLS["Ejecuta Tools paso a paso"]
    TOOLS --> VERIFY{"¿Todas las tareas\ndel plan resueltas?"}
    VERIFY -->|Falta info de 1 alumna| ASK["Pregunta puntual a Deby\n(guardando las demás tareas en pausa)"]
    VERIFY -->|Sí| RESP["Respuesta consolidada clara en WhatsApp"]
```

---

## 4. Diseño Detallado del Nuevo Orquestador (Inteligente y Económico)

La clave para lograr **máxima comprensión con mínimo gasto de tokens** es dividir el trabajo en **3 capas limpias**:

### Capa 1: Fast-Path Quirúrgico (Costo: `0 tokens`)
Mantener en código Python **únicamente** lo que es 100% inequívoco y sin riesgo de error:
* Saludos puros de 1-2 palabras (`"hola"`, `"buen día"`, `"gracias"`).
* Respuestas exactas a propuestas con ID guardado (`"CANCELAR"`, `"MANTENER"` a una alerta de bajo cupo; `"CONFIRMAR"`/`"CANCELAR"` a una ficha física escaneada).
* **Regla de Oro:** Nunca usar regex para intentar "entender" frases libres de gestión de la dueña (ni fechas + horarios + múltiples nombres). Si todas las APIs de IA fallaran a la vez, responder honestamente: *"Deby, el servicio de IA tuvo un corte momentáneo, reintentá en 1 minuto o cargalo desde el panel web"*, en vez de inventar un horario (`13:00`) o buscar una oración entera como nombre.

### Capa 2: Nodo `orquestador_planificador` con Salida Estructurada (JSON)
Antes de llamar a cualquier agente especialista, un **modelo ultra-económico y rapidísimo** (`gemini-2.5-flash-lite` — cuesta ~\$0.10 por millón de tokens de entrada) analiza el mensaje + los últimos 4 turnos humanos reales (sin alertas duplicadas) usando `with_structured_output(PlanEjecucion)`.

No recibe los esquemas completos de las 42 herramientas, sino un **índice ultra-compacto de capacidades (~250 tokens)** y devuelve un JSON pequeño:

```json
{
  "agente": "direccion",
  "requiere_aclaracion": false,
  "resumen_objetivo": "Activar plan de 12 clases y agendar hoy 08:00 a Nelda Nelda y Sol",
  "tareas": [
    {
      "id": 1,
      "accion": "renovar_o_asignar_plan_alumna",
      "alumna": "Nelda Nelda",
      "parametros": { "plan": "12 clases" },
      "estado": "pendiente"
    },
    {
      "id": 2,
      "accion": "renovar_o_asignar_plan_alumna",
      "alumna": "Sol",
      "parametros": { "plan": "12 clases" },
      "estado": "pendiente"
    },
    {
      "id": 3,
      "accion": "agendar_alumna_en_turno_duena",
      "alumna": "Nelda Nelda",
      "parametros": { "fecha": "2026-11-30", "hora": "08:00" },
      "estado": "pendiente"
    },
    {
      "id": 4,
      "accion": "agendar_alumna_en_turno_duena",
      "alumna": "Sol",
      "parametros": { "fecha": "2026-11-30", "hora": "08:00" },
      "estado": "pendiente"
    }
  ],
  "tools_necesarias": [
    "renovar_o_asignar_plan_alumna",
    "agendar_alumna_en_turno_duena"
  ]
}
```

#### ¿Qué gana el bot inmediatamente con este paso?
1. **Entiende pedidos múltiples sin perder personas ni acciones:** Si pedís *"agendá a 3 alumnas y cambiáles el plan"*, el JSON genera explícitamente los 6 ítems antes de arrancar.
2. **Desambiguación de fecha vs. hora con IA real:** Nunca más confunde `"Martes 01/12 19hs"` con `13:00 hs`; extrae `"fecha": "2026-12-01"` y `"hora": "19:00"` de forma explícita.
3. **También sirve para Alumnas y Prospectos:** Si una alumna pregunta *"¿Cuánto sale el plan de 8 clases y qué horarios tienen el jueves?"*, el planificador detecta **2 tareas** (`obtener_planes_y_precios` + `consultar_turnos_disponibles`) y el ejecutor responde ambas en un solo mensaje, sin quedarse atrapado en un solo agente (`turnos` vs `finanzas`).
4. **Cero adivinanza de tools por keywords:** No importa si Deby dice *"activalo"*, *"cargale"*, *"habilitale"* o *"ponele el abono"*: el planificador semántico siempre selecciona `renovar_o_asignar_plan_alumna`.

### Capa 3: Ejecutor Ligero con Checklist + HITL Basado en Plan
* El **Ejecutor** (`gemini-2.5-flash` para `DUENA`/multitarea, `gemini-2.5-flash-lite` para consultas simples de alumnas) recibe:
  * Un **System Prompt modular y corto** (~450 tokens en vez de ~3.000 tokens).
  * **Solo las 2 a 4 herramientas** que listó `tools_necesarias` (~500 tokens en vez de ~3.600 tokens).
  * La **Checklist de Tareas** en formato compacto para ejecutar todas en paralelo (`parallel tool calls`).
* **HITL Inteligente (Sin Amnesia):**
  * Si en el ejemplo anterior `"Nelda Nelda"` matchea exacto pero `"Sol"` devuelve 2 candidatas, el sistema **ejecuta lo que ya es seguro** (o pausa solo las tareas de `"Sol"`) y guarda la lista completa en `conversacion.metadata['plan_pendiente']`.
  * Cuando Deby responde `"Sol Schenone"`, el sistema reemplaza `"Sol" → "Sol Schenone"` en las tareas 2 y 4 pendientes y **completa automáticamente tanto el plan como la reserva**, en lugar de mostrarle solamente la ficha!

---

## 5. Matemática Real de Tokens y Costos (Antes vs. Después)

¿Usar IA en el orquestador encarece el bot? **Al contrario: lo abarata.**

| Componente por Turno Complejo de Deby | Arquitectura Actual (Keywords + Prompt Gigante) | Nueva Arquitectura (Planificador JSON + Ejecutor Ligero) |
| :--- | :---: | :---: |
| **Paso 1: Orquestador / Planificador** (`gemini-2.5-flash-lite`) | 0 tokens *(no entiende tareas)* | ~650 in + ~120 out = **770 tokens** |
| **System Prompt del Ejecutor** | ~3.000 tokens *(todo pegado)* | ~500 tokens *(modular)* |
| **Definiciones de Tools enviadas** | ~3.600 tokens *(15–22 tools)* | ~600 tokens *(solo 2–4 tools exactas)* |
| **Historial conversacional** | ~1.100 tokens *(sucio con alertas duplicadas)* | ~350 tokens *(4 turnos humanos limpios)* |
| **Total 1ra llamada del Ejecutor** | **~7.700 tokens** | **~1.450 tokens** |
| **Total con 2da llamada (síntesis tras tools)** | **~15.500 – 19.000 tokens** | **~3.800 – 4.600 tokens** |
| **Costo estimado por 1.000 mensajes complejos** | ~\$5.00 – \$7.00 USD | **~\$1.10 – \$1.60 USD** *(~70% ahorro)* |

> **Bonus de ahorro extra:**
> * **Para consultas simples de alumnas** (ej. *"¿Qué horarios hay mañana?"*, *"¿Cuánto sale?"*): el Planificador detecta `cantidad_tareas == 1` y `tipo == lectura_simple` → ejecuta la tool directamente con **Return-Direct Bypass** (1 sola llamada de `flash-lite`, ~800 tokens totales!).
> * **Prompt Caching:** Al tener un catálogo estático en el Planificador y prompts cortos estables en el Ejecutor, Gemini aplica *Implicit Context Caching* automáticamente en el prefijo repetido.

---

## 6. Hoja de Ruta Recomendada (En 3 Fases Progresivas)

Para implementar esto de forma limpia, segura y sin romper Estética (cumpliendo la regla de aislamiento de marcas en `engine/plugins/asistente/`):

### ✅ Fase 1: Parches Críticos Inmediatos (Impacto instantáneo, bajo riesgo)
1. **Sanear `base.py` (Eliminar el `404` de `llama-3.3-70b-versatile`):**
   * Quitar modelos inexistentes/deprecados (`llama-3.3-70b-versatile`, `gemini-1.5-flash`, `gemini-2.0-flash-lite`).
   * Dejar un tiering limpio y probado:
     * `get_llm_fast()` → `gemini-2.5-flash-lite` (para planificador, triaje y tareas simples).
     * `get_llm_smart()` → `gemini-2.5-flash` (para ejecución compleja de `agente_direccion` con tools).
     * Fallback verificado y funcional (sin colapsar hacia el simulador regex).
2. **Eliminar el doble registro de la alerta de las 09:15:**
   * En `notificar_clases_una_alumna.py`, dejar solo un registro en `MensajeWhatsAppLog`.
3. **Limpiar la ventana de historial en `runner.py`:**
   * Excluir `alerta_clase_una_alumna`, `resumen_nocturno_duena` y `consulta_cancelacion_duena` de los últimos 6 mensajes de contexto del LLM (solo incluirlas si Deby responde citando ese mensaje con Reply).
4. **Evitar auto-spam de `notificacion_duena`:**
   * Si la reserva/renovación fue ejecutada por `agente_direccion` a pedido de Deby, no disparar las 4 notificaciones paralelas de *"Aviso Dirección"* en el mismo chat (ella ya recibe el resumen consolidado).
5. **Desactivar el "Simulador Regex" para comandos complejos de `DUENA`:**
   * Evitar que un error transitorio de API termine ejecutando regex viejos que confunden `01/12` con `13:00 hs`.

### 🚀 Fase 2: Implementar el Nodo `orquestador_planificador` (Tu idea central)
1. Crear `engine/plugins/asistente/backend/agents/planner.py` con el esquema Pydantic `PlanEjecucion` (`agente`, `tareas[]`, `tools_necesarias[]`, `requiere_aclaracion`).
2. Reemplazar el enrutamiento ciego de `router.py` y el filtrado por keywords de `seleccionar_herramientas_direccion()` por la salida del Planificador.
3. Reducir `SYSTEM_PROMPT_DIRECCION` a un prompt limpio, modular y ordenado (~500 tokens), inyectando la **Lista de Tareas** en el estado de LangGraph (`state["plan_tareas"]`).
4. Permitir que el Planificador también descomponga mensajes mixtos de alumnas (ej. horarios + precios en un solo turno).

### 🎯 Fase 3: HITL Basado en Lista de Tareas (Cero Amnesia)
1. Reemplazar `accion_pendiente` (que hoy solo guarda 1 acción y 1 persona) por `plan_pendiente` (que guarda el JSON completo de tareas).
2. Si falta desambiguar 1 alumna (ej. *"Sol"* entre 2 opciones), al responder Deby `"Sol Schenone"`, el grafo reanuda y ejecuta **todas las tareas asociadas a ese plan** (activar plan + agendar clase + cualquier otra alumna pendiente).
3. Agregar una suite de 10 tests automatizados con casos reales de Deby (ej. *"activar plan 12 clases y agendar hoy 8am a Nelda y Sol"*, *"Martes 01/12 19hs anotar a Luz Dobias"*, *"mover clase por feriado"*) para garantizar 0 regresiones antes de cada deploy.

---

## 7. Resumen Ejecutivo

Tu diagnóstico dio en el clavo: **el bot no necesita un modelo más caro, necesita pensar en 2 pasos (Planificar primero → Ejecutar después con las herramientas exactas)**, y sacarse de encima el simulador regex viejo y el bug del modelo `404` que hoy lo sabotean por detrás.

Si te parece bien esta arquitectura, podemos arrancar implementando **Fase 1 + Fase 2** de forma limpia y probarla con los mismos mensajes reales de tu historial antes de subirla a producción.
