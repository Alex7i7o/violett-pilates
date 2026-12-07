import json
import logging
import re
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field
from langchain_core.messages import SystemMessage, HumanMessage

from .base import get_llm_fast, extraer_texto, get_current_date_str

logger = logging.getLogger(__name__)


class TareaPlan(BaseModel):
    paso: int = Field(description="Número secuencial de la tarea (1, 2, 3...)")
    tool: str = Field(description="Nombre exacto de la herramienta del catálogo a invocar")
    descripcion: str = Field(description="Instrucción breve y concreta con nombre limpio de alumna, fecha y hora si aplica")
    alumna: Optional[str] = Field(default=None, description="Nombre limpio de la alumna (nunca frases ni pronombres)")
    fecha: Optional[str] = Field(default=None, description="Fecha en formato YYYY-MM-DD o referencia clara ('hoy', 'mañana', día)")
    hora: Optional[str] = Field(default=None, description="Hora en formato 24hs HH:MM (ej: '08:00', '19:00')")


class PlanOrquestacion(BaseModel):
    agente: Literal[
        "agente_direccion",
        "agente_turnos",
        "agente_finanzas",
        "agente_profesores",
        "agente_recepcionista",
    ] = Field(description="Agente especialista responsable de ejecutar el plan")
    resumen_objetivo: str = Field(description="Objetivo completo del usuario en una sola frase clara")
    tareas: List[TareaPlan] = Field(
        default_factory=list,
        description="Lista ordenada de TODAS las tareas atómicas a realizar (1 tarea por cada persona y por cada acción)",
    )
    tools_necesarias: List[str] = Field(
        default_factory=list,
        description="Nombres exactos sin duplicados de las tools del catálogo requeridas para cumplir todas las tareas",
    )
    es_consulta_simple: bool = Field(
        default=False,
        description="True solo si es un saludo o una única consulta simple de lectura de 1 sola tool",
    )


# Catálogos ultra-compactos (1 línea por herramienta -> mínimo consumo de tokens)
CATALOGO_DUENA = """CATÁLOGO DE HERRAMIENTAS (ROL: DUEÑA / DIRECCIÓN):
[AGENDA Y RESERVAS]
- consultar_agenda_completa_dia: Ver grilla de clases del día, alumnas inscriptas y camillas libres.
- agendar_alumna_en_turno_duena: Anotar/inscribir a 1 alumna en una clase existente (soporta manual/forzar).
- crear_clase_y_agendar_alumna_duena: Abrir/crear una clase nueva extraordinaria y opcionalmente anotar alumna.
- cancelar_reserva_alumna_duena: Sacar/desanotar a 1 alumna de una clase puntual.
- reprogramar_o_mover_reserva_alumna_duena: Mover a 1 alumna de un turno a otro.
- mover_o_reprogramar_clase_completa_duena: Trasladar una clase entera (todas las alumnas y profe) a otro día/hora.
- cancelar_o_eliminar_clase_agenda_duena: Cancelar/eliminar 1 clase puntual o TODAS las clases de un día entero (ej. feriado, todas_las_del_dia=True).
- responder_propuesta_cancelacion_duena: Responder CANCELAR o MANTENER a una alerta de clase con 0-1 alumna.
- apartar_camilla_duena: Bloquear/apartar una camilla (mantenimiento/dirección).
- liberar_camilla_bloqueada_duena: Desbloquear una camilla apartada.
- analizar_optimizacion_turnos_proximos: Analizar clases con poca gente para consolidar/optimizar.

[PLANES, CRÉDITOS Y FICHAS]
- consultar_alumna_detalle: Ver ficha, plan activo, créditos y próximas clases de 1 alumna.
- renovar_o_asignar_plan_alumna: Activar, cargar, asignar o renovar un plan mensual (4/8/12 clases) a 1 alumna.
- ajustar_creditos_alumna_duena: Sumar o restar créditos/clases sueltas (recuperos, regalos, ajustes) a 1 alumna.
- dar_baja_plan_alumna_duena: Dar de baja definitiva el abono de 1 alumna.
- consultar_asistencias_alumna_duena: Ver historial de clases asistidas de 1 alumna.
- corregir_asistencia_alumna_duena: Corregir presente/ausente de una alumna en una fecha.
- corregir_asistencia_retroactiva_duena: Corregir asistencia retroactiva histórica.
- confirmar_sincronizacion_ficha_duena: Confirmar o cancelar guardado de ficha física escaneada.
- consultar_esquema_fijo_alumna: Ver días fijos recurrentes de 1 alumna.
- asignar_horario_fijo_alumna: Poner fija a 1 alumna en días/horarios del esquema.
- dar_baja_horario_fijo_alumna: Quitar horario fijo recurrente a 1 alumna.
- vincular_alumnas_inseparables: Vincular 2 alumnas que asisten juntas (ej: madre e hija).
- guardar_preferencia_alumna: Guardar nota o preferencia de 1 alumna.
- consultar_preferencias_o_vinculos: Consultar notas/vínculos de 1 alumna.

[ESQUEMA SEMANAL Y PROFESORAS]
- consultar_esquema_semanal_completo_duena: Ver la grilla fija semanal completa del estudio.
- agregar_horario_esquema_semanal_duena: Agregar un horario fijo recurrente al esquema semanal.
- dar_baja_horario_esquema_semanal_duena: Borrar/eliminar para siempre un horario del esquema semanal.
- reasignar_profesora_directo: Cambiar la profesora de una clase puntual.
- reasignar_todas_las_clases_profesor_duena: Transferir todas las clases de un profe a otro.
- buscar_reemplazo_orden_duena: Buscar qué profesora puede cubrir una clase.
- registrar_asistencia_clase_profesor: Marcar asistencia de alumnas en una clase dictada.
- consultar_clases_sin_asistencia_hoy: Ver qué clases de hoy faltan marcar asistencia.

[REPORTES, PAGOS Y COMUNICACIONES]
- obtener_reporte_facturacion: Reporte de facturación/ingresos del mes o semana.
- obtener_reporte_facturacion_semanal: Facturación semanal.
- obtener_reporte_ocupacion_hoy: Ocupación de camillas de hoy.
- obtener_reporte_ocupacion_mes: Porcentaje de ocupación / clases llenas del mes.
- obtener_metricas_alumnas_duena: Cantidad total de alumnas activas y métricas.
- aprobar_comprobante_pago: Aprobar/acreditar un comprobante de transferencia pendiente.
- rechazar_comprobante_pago: Rechazar un comprobante de pago.
- consultar_ultimas_resenas_duena: Ver opiniones/reseñas web de alumnas.
- enviar_mensaje_whatsapp_alumna_duena: Enviar un mensaje de WhatsApp a una alumna.
- reactivar_ia_conversacion_duena: Reactivar el bot IA en un chat pausado en atención manual.
- contactar_prospectos_desde_lista: Contactar prospectos interesados."""

CATALOGO_ALUMNA = """CATÁLOGO DE HERRAMIENTAS (ROL: ALUMNA / PROSPECTO):
- consultar_turnos_disponibles: Ver horarios y camillas libres del estudio en una fecha/día.
- consultar_mis_reservas_alumna: Ver las clases ya agendadas / próxima clase de la alumna.
- reservar_camilla_turno: Reservar una camilla para la alumna en fecha y hora.
- cancelar_reserva_alumna: Cancelar una reserva de la alumna (regla 24hs).
- reprogramar_reserva_alumna: Cambiar una clase ya agendada por otro día/horario.
- anotar_lista_espera_alumna: Anotar en lista de espera si la clase está llena.
- consultar_estado_plan_alumna: Consultar cuántas clases/créditos le quedan y vencimiento del abono.
- obtener_planes_y_precios: Informar planes mensuales (4/8/12 clases) y precios vigentes.
- obtener_datos_transferencia_estudio: Pasar alias/CBU/datos bancarios para transferir.
- registrar_prospecto_o_clase_prueba: Registrar nueva interesada o coordinar clase inaugural/prueba.
- enviar_ubicacion_gps_estudio: Enviar ubicación/mapa del estudio en Ramos Mejía.
- consultar_a_la_duena: Elevar consulta especial administrativa a Débora.
- derivar_a_atencion_humana: Derivar inmediatamente si pide hablar con persona humana/Débora o tiene queja/reclamo."""

CATALOGO_PROFESOR = """CATÁLOGO DE HERRAMIENTAS (ROL: PROFESOR):
- registrar_asistencia_clase_profesor: Marcar presentes/ausentes en una clase dictada.
- consultar_clases_sin_asistencia_hoy: Ver clases pendientes de tomar asistencia hoy.
- consultar_mis_clases_profesor: Consultar el cronograma de clases asignadas al profesor.
- gestionar_ausencia_y_buscar_reemplazo: Avisar ausencia del profesor y buscar suplente.
- consultar_turnos_disponibles: Consultar grilla general de turnos.
- consultar_a_la_duena: Elevar consulta a Débora."""

# Allowlists estrictas por rol (Zero-Trust)
TOOLS_PERMITIDAS_ALUMNA = {
    "consultar_turnos_disponibles",
    "consultar_mis_reservas_alumna",
    "reservar_camilla_turno",
    "cancelar_reserva_alumna",
    "reprogramar_reserva_alumna",
    "anotar_lista_espera_alumna",
    "consultar_estado_plan_alumna",
    "obtener_planes_y_precios",
    "obtener_datos_transferencia_estudio",
    "registrar_prospecto_o_clase_prueba",
    "enviar_ubicacion_gps_estudio",
    "consultar_a_la_duena",
    "derivar_a_atencion_humana",
}

TOOLS_PERMITIDAS_PROFESOR = {
    "registrar_asistencia_clase_profesor",
    "consultar_clases_sin_asistencia_hoy",
    "consultar_mis_clases_profesor",
    "gestionar_ausencia_y_buscar_reemplazo",
    "consultar_turnos_disponibles",
    "consultar_a_la_duena",
}

# Dependencias seguras: tools compañeras que evitan bloqueos en 2da iteración sin inflar el catálogo
COMPANION_TOOLS_DUENA: Dict[str, List[str]] = {
    "agendar_alumna_en_turno_duena": ["consultar_agenda_completa_dia", "ajustar_creditos_alumna_duena"],
    "renovar_o_asignar_plan_alumna": ["consultar_alumna_detalle"],
    "crear_clase_y_agendar_alumna_duena": ["consultar_agenda_completa_dia"],
    "reprogramar_o_mover_reserva_alumna_duena": ["consultar_agenda_completa_dia"],
    "cancelar_reserva_alumna_duena": ["consultar_agenda_completa_dia"],
    "responder_propuesta_cancelacion_duena": ["consultar_agenda_completa_dia", "agendar_alumna_en_turno_duena", "reasignar_profesora_directo"],
    "ajustar_creditos_alumna_duena": ["consultar_alumna_detalle"],
}

SALUDOS_PUROS = {
    "hola", "hola!", "buenas", "buen dia", "buen día", "buenas tardes",
    "buenas noches", "que tal", "qué tal", "gracias", "muchas gracias",
    "chau", "adios", "adiós", "hasta luego"
}

KEYWORDS_HUMANO_FAST = [
    r'\b(hablar|comunicar\w*|pasame|atenci[oó]n|charlar|contactar)\b.*?\b(persona|humano|recepcion\w*|alguien|deby|d[eé]bora|real)\b',
    r'\b(queja|reclamo|inconform\w+|disconform\w+)\b',
    r'\bno\s+quiero\s+(un\s+|el\s+)?bot\b',
    r'\bpersona\s+real\b',
    r'\bhumano\b',
    r'\batenci[oó]n\s+al\s+cliente\b',
]


def _extraer_ultimos_turnos_compactos(messages, max_turnos: int = 4) -> str:
    """Extrae los últimos turnos de diálogo humano en formato compacto para el planificador (~150 tokens)."""
    lineas = []
    for m in messages[-(max_turnos + 1):-1]:
        tipo = getattr(m, 'type', '')
        if tipo not in ('human', 'user', 'ai', 'assistant'):
            continue
        txt = extraer_texto(getattr(m, 'content', '')).strip()
        if not txt:
            continue
        if len(txt) > 220:
            txt = txt[:220] + "..."
        pref = "Usuario" if tipo in ('human', 'user') else "Asistente"
        lineas.append(f"{pref}: {txt}")
    return "\n".join(lineas[-max_turnos:]) if lineas else "(Sin historial previo reciente)"


def _fast_path_plan(last_user_msg: str, rol: str, hay_historial: bool) -> Optional[dict]:
    """
    Fast-Path ultra-seguro de 0 tokens SOLO para casos 100% inequívocos y atómicos.
    Jamás intenta parsear órdenes compuestas ni fechas/horas con regex.
    """
    t = last_user_msg.lower().strip()
    t_sin_punct = re.sub(r'[¡!¿?.,]+$', '', t).strip()

    # 1. Saludos puros
    if t_sin_punct in SALUDOS_PUROS:
        return {
            "target_agent": "agente_recepcionista",
            "plan_resumen": "Responder saludo cordial",
            "plan_tareas": [],
            "tools_planificadas": [],
            "es_consulta_simple": True,
        }

    # 2. Solicitud explícita de humano / queja (no dueña)
    if rol != "DUENA" and any(re.search(p, t) for p in KEYWORDS_HUMANO_FAST):
        return {
            "target_agent": "agente_recepcionista",
            "plan_resumen": "Derivar inmediatamente a atención humana",
            "plan_tareas": [
                {
                    "paso": 1,
                    "tool": "derivar_a_atencion_humana",
                    "descripcion": "Derivar el chat a atención humana por solicitud o reclamo de la clienta",
                    "alumna": None,
                    "fecha": None,
                    "hora": None,
                }
            ],
            "tools_planificadas": ["derivar_a_atencion_humana"],
            "es_consulta_simple": False,
        }

    # 3. Propuesta de ficha física pendiente de confirmación (DUENA)
    if rol == "DUENA" and "propuesta de sincronización de ficha física" in t:
        return {
            "target_agent": "agente_direccion",
            "plan_resumen": "Confirmar o cancelar sincronización de ficha física",
            "plan_tareas": [
                {
                    "paso": 1,
                    "tool": "confirmar_sincronizacion_ficha_duena",
                    "descripcion": "Ejecutar confirmación o cancelación de la ficha física pendiente según la respuesta de Deby",
                    "alumna": None,
                    "fecha": None,
                    "hora": None,
                }
            ],
            "tools_planificadas": ["confirmar_sincronizacion_ficha_duena"],
            "es_consulta_simple": False,
        }

    # 4. Respuesta exacta CANCELAR / MANTENER a alerta de consulta de agenda (DUENA)
    if rol == "DUENA" and ("consulta de agenda" in t or "solo 1 alumna" in t or "0 camillas" in t):
        ultima_linea = last_user_msg.strip().splitlines()[-1].strip().lower()
        ultima_clean = re.sub(r'[¡!¿?.,]+$', '', ultima_linea).strip()
        if ultima_clean in ("cancelar", "cancelala", "si cancelar", "sí cancelar", "mantener", "dejala", "dejarla"):
            decision = "CANCELAR" if "cancel" in ultima_clean else "MANTENER"
            return {
                "target_agent": "agente_direccion",
                "plan_resumen": f"Responder {decision} a propuesta de cancelación de clase",
                "plan_tareas": [
                    {
                        "paso": 1,
                        "tool": "responder_propuesta_cancelacion_duena",
                        "descripcion": f"Aplicar decisión {decision} a la clase citada en el aviso de Consulta de Agenda",
                        "alumna": None,
                        "fecha": None,
                        "hora": None,
                    }
                ],
                "tools_planificadas": ["responder_propuesta_cancelacion_duena"],
                "es_consulta_simple": False,
            }

    return None


def _parsear_json_fallback(texto: str) -> Optional[PlanOrquestacion]:
    """Fallback robusto si el modelo respondió JSON como texto plano."""
    if not texto:
        return None
    m = re.search(r'\{.*\}', texto, re.DOTALL)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
        return PlanOrquestacion(**data)
    except Exception as ex:
        logger.warning(f"[PLANNER JSON FALLBACK] No se pudo parsear JSON: {ex}")
        return None


def _expandir_y_validar_tools(tools_raw: List[str], rol: str, valid_duena_names: set) -> List[str]:
    """Filtra estrictamente por allowlist del rol y agrega dependencias compañeras mínimas (tope 7)."""
    if rol == "DUENA":
        allowed = valid_duena_names
    elif rol == "PROFESOR":
        allowed = TOOLS_PERMITIDAS_PROFESOR
    else:
        allowed = TOOLS_PERMITIDAS_ALUMNA

    result = []
    for t_name in tools_raw:
        clean = (t_name or "").strip()
        if clean in allowed and clean not in result:
            result.append(clean)

    # Dependencias seguras solo para DUENA (evita 2da vuelta ciega si falta info o créditos)
    if rol == "DUENA":
        extras = []
        for t_name in list(result):
            for comp in COMPANION_TOOLS_DUENA.get(t_name, []):
                if comp in allowed and comp not in result and comp not in extras:
                    extras.append(comp)
        for comp in extras:
            if len(result) < 8:
                result.append(comp)

    return result


def planificar_orquestacion(
    last_user_msg: str,
    rol: str,
    messages: list,
    alumna_activa_nombre: str = "",
    valid_duena_names: Optional[set] = None,
) -> dict:
    """
    Orquestador Planificador de Violett Pilates (Plan-and-Execute ligero):
    1. Evalúa Fast-Path atómico de 0 tokens.
    2. Si requiere comprensión, invoca un modelo ultra-económico (flash-lite) con salida JSON estricta
       para descomponer TODAS las acciones/personas en una checklist de tareas y elegir solo las tools exactas.
    """
    fast = _fast_path_plan(last_user_msg, rol, hay_historial=len(messages) > 1)
    if fast:
        logger.info(f"[ORQUESTADOR FAST-PATH] 0 tokens -> {fast['target_agent']} | Tools: {fast['tools_planificadas']}")
        return fast

    llm_fast = get_llm_fast(tools=None, temperature=0.0, max_tokens=500)
    if not llm_fast:
        return {}

    fecha_hoy = get_current_date_str()
    historial_compacto = _extraer_ultimos_turnos_compactos(messages, max_turnos=4)

    if rol == "DUENA":
        catalogo = CATALOGO_DUENA
        agente_default = "agente_direccion"
        regla_rol = (
            "El usuario es Deby (DUEÑA). Elegí siempre agente='agente_direccion'. "
            "Si pide varias acciones o varias personas (ej: activar plan + agendar a 2 o 3 alumnas, o anotar y cambiar profe), "
            "creá UNA TAREA ATÓMICA POR CADA PERSONA Y CADA ACCIÓN en orden lógico "
            "(ej: primero activar/renovar plan o sumar créditos, después agendar en la clase)."
        )
    elif rol == "PROFESOR":
        catalogo = CATALOGO_PROFESOR
        agente_default = "agente_profesores"
        regla_rol = "El usuario es PROFESOR. Elegí agente='agente_profesores'."
    else:
        catalogo = CATALOGO_ALUMNA
        agente_default = "agente_turnos"
        regla_rol = (
            "El usuario es ALUMNA o PROSPECTO. Elegí el agente principal entre: "
            "agente_turnos (horarios, reservas, cancelaciones, reprogramaciones, lista de espera, o consultas mixtas horarios+precios), "
            "agente_finanzas (solo precios, planes, créditos/saldo, transferencia), "
            "agente_recepcionista (dudas generales sobre el método, ubicación, primera vez, o derivación humana)."
        )

    ctx_alumna = f"\nAlumna activa reciente en contexto: {alumna_activa_nombre}" if (rol == "DUENA" and alumna_activa_nombre) else ""

    prompt_planificador = f"""Sos el Orquestador Planificador de Violett Pilates. Tu única función es ENTENDER el pedido del usuario y armar la LISTA DE TAREAS atómicas y las herramientas exactas antes de ejecutar nada.

CONTEXTO:
- Fecha hoy: {fecha_hoy}
- Rol del usuario: {rol}{ctx_alumna}
- {regla_rol}

REGLAS CRÍTICAS DE PLANIFICACIÓN:
1. DESCOMPOSICIÓN TOTAL: Si el mensaje menciona 2 o 3 personas y/o 2 acciones (ej. "activar plan de 12 clases y agendar hoy 8am a Nelda y Sol"), generá 1 tarea por cada persona y acción (4 tareas en total). Nunca omitas personas ni acciones.
2. FECHA vs HORA: Separálas siempre con precisión. En "Martes 01/12 19hs", la fecha es "2026-12-01" (o "01/12") y la hora es "19:00". Jamás confundas el día del mes con la hora.
3. NOMBRES LIMPIOS: En el campo `alumna` poné SOLO el nombre de la persona (ej: "Luz Dobias", "Nelda Nelda", "Sol"), jamás frases del comando ni pronombres ("ella", "las dos"). Si usa pronombres, resolvelos mirando el historial.
4. CONTINUIDAD: Si el mensaje es una continuación ("Y nelda nelda", "Sol Schenone", "Sí, agregale 1 crédito y anotala"), conectalo con el objetivo del historial reciente.
5. VERBOS FLEXIBLES: "activar/cargar/poner/asignar/renovar un plan o abono" -> `renovar_o_asignar_plan_alumna`. "anotar/agendar/inscribir/sumar a clase" -> `agendar_alumna_en_turno_duena`. "sumar/restar/descontar créditos o clases sueltas" -> `ajustar_creditos_alumna_duena`.
6. SOLO TOOLS DEL CATÁLOGO: En `tools_necesarias` usá únicamente los nombres exactos listados abajo.

{catalogo}

HISTORIAL RECIENTE:
{historial_compacto}"""

    plan_obj: Optional[PlanOrquestacion] = None
    try:
        structured_llm = llm_fast.with_structured_output(PlanOrquestacion)
        res = structured_llm.invoke([
            SystemMessage(content=prompt_planificador),
            HumanMessage(content=f"Mensaje actual del usuario:\n{last_user_msg}"),
        ])
        if isinstance(res, PlanOrquestacion):
            plan_obj = res
        elif isinstance(res, dict):
            plan_obj = PlanOrquestacion(**res)
    except Exception as ex_struct:
        logger.warning(f"[ORQUESTADOR PLANNER] Structured output falló ({ex_struct}), intentando fallback JSON plano...")
        try:
            json_hint = (
                "\n\nRespondé ÚNICAMENTE con un objeto JSON válido con las claves: "
                "agente, resumen_objetivo, tareas (lista de {paso, tool, descripcion, alumna, fecha, hora}), "
                "tools_necesarias (lista de strings), es_consulta_simple (bool)."
            )
            raw_resp = llm_fast.invoke([
                SystemMessage(content=prompt_planificador + json_hint),
                HumanMessage(content=f"Mensaje actual del usuario:\n{last_user_msg}"),
            ])
            plan_obj = _parsear_json_fallback(extraer_texto(getattr(raw_resp, "content", "")))
        except Exception as ex_fb:
            logger.warning(f"[ORQUESTADOR PLANNER] Fallback JSON también falló: {ex_fb}")
            return {}

    if not plan_obj:
        return {}

    # Asegurar que el agente respete el rol (Zero-Trust)
    target_agent = plan_obj.agente or agente_default
    if rol == "DUENA":
        target_agent = "agente_direccion"
    elif rol == "PROFESOR":
        target_agent = "agente_profesores"
    elif target_agent in ("agente_direccion", "agente_profesores"):
        target_agent = "agente_turnos"

    # Recolectar todas las tools nombradas en tools_necesarias + tareas
    raw_tools = list(plan_obj.tools_necesarias or [])
    for t in (plan_obj.tareas or []):
        if t.tool and t.tool not in raw_tools:
            raw_tools.append(t.tool)

    tools_validadas = _expandir_y_validar_tools(raw_tools, rol, valid_duena_names or set())
    tareas_dicts = [t.model_dump() for t in (plan_obj.tareas or [])]

    # Una orden de DUENA o con múltiples tareas jamás es consulta simple
    es_simple = bool(plan_obj.es_consulta_simple) and rol != "DUENA" and len(tareas_dicts) <= 1

    # Si es alumna/prospecto y pidió tareas mixtas (turnos + finanzas), enviar a agente_turnos (tiene ambos)
    if rol not in ("DUENA", "PROFESOR"):
        tiene_turnos = any(t in tools_validadas for t in ("consultar_turnos_disponibles", "reservar_camilla_turno", "consultar_mis_reservas_alumna", "cancelar_reserva_alumna", "reprogramar_reserva_alumna", "anotar_lista_espera_alumna"))
        tiene_finanzas = any(t in tools_validadas for t in ("obtener_planes_y_precios", "consultar_estado_plan_alumna", "obtener_datos_transferencia_estudio"))
        if tiene_turnos and tiene_finanzas:
            target_agent = "agente_turnos"
            es_simple = False

    logger.info(
        f"[ORQUESTADOR PLANNER] Objetivo: '{plan_obj.resumen_objetivo}' | Agente: {target_agent} | "
        f"Tareas: {len(tareas_dicts)} | Tools ({len(tools_validadas)}): {tools_validadas}"
    )
    print(
        f"[ORQUESTADOR PLANNER] '{plan_obj.resumen_objetivo}' -> {target_agent} | "
        f"{len(tareas_dicts)} tarea(s) | Tools: {tools_validadas}",
        flush=True,
    )

    return {
        "target_agent": target_agent,
        "plan_resumen": plan_obj.resumen_objetivo,
        "plan_tareas": tareas_dicts,
        "tools_planificadas": tools_validadas,
        "es_consulta_simple": es_simple,
    }


def formatear_plan_para_ejecutor(plan_resumen: str, plan_tareas: List[dict]) -> str:
    """Formatea la lista de tareas de forma ultra-compacta para guiar al Agente Ejecutor."""
    if not plan_resumen and not plan_tareas:
        return ""
    lineas = ["PLAN DE TAREAS DEL ORQUESTADOR (CUMPLÍ TODOS LOS PASOS):"]
    if plan_resumen:
        lineas.append(f"Objetivo: {plan_resumen}")
    for idx, t in enumerate(plan_tareas or [], start=1):
        paso = t.get("paso", idx)
        tool = t.get("tool", "")
        desc = t.get("descripcion", "")
        extras = []
        if t.get("alumna"):
            extras.append(f"alumna='{t['alumna']}'")
        if t.get("fecha"):
            extras.append(f"fecha='{t['fecha']}'")
        if t.get("hora"):
            extras.append(f"hora='{t['hora']}'")
        ext_str = f" [{', '.join(extras)}]" if extras else ""
        lineas.append(f"{paso}. {tool}: {desc}{ext_str}")
    lineas.append("Ejecutá TODAS las tareas indicadas (podés invocar varias tools en el mismo paso) y respondé con un resumen consolidado.")
    return "\n".join(lineas)
