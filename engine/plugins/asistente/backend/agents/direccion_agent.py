import logging
from langchain_core.messages import SystemMessage
from ..tools.reportes_tools import (
    obtener_reporte_facturacion,
    obtener_reporte_facturacion_semanal,
    obtener_reporte_ocupacion_hoy,
    obtener_reporte_ocupacion_mes,
    contactar_prospectos_desde_lista
)
from ..tools.optimizacion_tools import (
    analizar_optimizacion_turnos_proximos,
    vincular_alumnas_inseparables,
    guardar_preferencia_alumna,
    consultar_preferencias_o_vinculos
)
from ..tools.profesores_tools import (
    reasignar_profesora_directo,
    reasignar_todas_las_clases_profesor_duena,
    buscar_reemplazo_orden_duena,
    registrar_asistencia_clase_profesor,
    consultar_clases_sin_asistencia_hoy
)
from ..tools.finanzas_tools import (
    aprobar_comprobante_pago,
    rechazar_comprobante_pago
)
from ..tools.gestion_tools import (
    renovar_o_asignar_plan_alumna,
    consultar_alumna_detalle,
    consultar_asistencias_alumna_duena,
    corregir_asistencia_retroactiva_duena,
    corregir_asistencia_alumna_duena,
    confirmar_sincronizacion_ficha_duena,
    agendar_alumna_en_turno_duena,
    cancelar_reserva_alumna_duena,
    consultar_agenda_completa_dia,
    crear_clase_y_agendar_alumna_duena,
    obtener_metricas_alumnas_duena,
    ajustar_creditos_alumna_duena,
    consultar_esquema_fijo_alumna,
    asignar_horario_fijo_alumna,
    dar_baja_horario_fijo_alumna,
    apartar_camilla_duena,
    liberar_camilla_bloqueada_duena,
    dar_baja_plan_alumna_duena,
    consultar_ultimas_resenas_duena,
    agregar_horario_esquema_semanal_duena,
    consultar_esquema_semanal_completo_duena,
    dar_baja_horario_esquema_semanal_duena,
    enviar_mensaje_whatsapp_alumna_duena,
    reprogramar_o_mover_reserva_alumna_duena,
    mover_o_reprogramar_clase_completa_duena,
    cancelar_o_eliminar_clase_agenda_duena,
    responder_propuesta_cancelacion_duena,
    reactivar_ia_conversacion_duena
)
from .base import get_llm_smart, FORMATO_WHATSAPP_RULES, get_current_date_str, extraer_texto
from .planner import formatear_plan_para_ejecutor

logger = logging.getLogger(__name__)

TOOLS_REPORTES = [
    obtener_reporte_facturacion,
    obtener_reporte_facturacion_semanal,
    obtener_reporte_ocupacion_hoy,
    obtener_reporte_ocupacion_mes,
    obtener_metricas_alumnas_duena,
    contactar_prospectos_desde_lista
]

TOOLS_AGENDA = [
    consultar_agenda_completa_dia,
    agendar_alumna_en_turno_duena,
    crear_clase_y_agendar_alumna_duena,
    cancelar_reserva_alumna_duena,
    reprogramar_o_mover_reserva_alumna_duena,
    mover_o_reprogramar_clase_completa_duena,
    cancelar_o_eliminar_clase_agenda_duena,
    apartar_camilla_duena,
    liberar_camilla_bloqueada_duena,
    analizar_optimizacion_turnos_proximos,
    responder_propuesta_cancelacion_duena
]

TOOLS_PROFESORES_ESQUEMA = [
    agregar_horario_esquema_semanal_duena,
    consultar_esquema_semanal_completo_duena,
    dar_baja_horario_esquema_semanal_duena,
    reasignar_profesora_directo,
    reasignar_todas_las_clases_profesor_duena,
    buscar_reemplazo_orden_duena,
    registrar_asistencia_clase_profesor,
    consultar_clases_sin_asistencia_hoy
]

TOOLS_ALUMNAS_PLANES = [
    consultar_alumna_detalle,
    consultar_asistencias_alumna_duena,
    corregir_asistencia_retroactiva_duena,
    corregir_asistencia_alumna_duena,
    confirmar_sincronizacion_ficha_duena,
    renovar_o_asignar_plan_alumna,
    ajustar_creditos_alumna_duena,
    dar_baja_plan_alumna_duena,
    consultar_esquema_fijo_alumna,
    asignar_horario_fijo_alumna,
    dar_baja_horario_fijo_alumna,
    vincular_alumnas_inseparables,
    guardar_preferencia_alumna,
    consultar_preferencias_o_vinculos,
    enviar_mensaje_whatsapp_alumna_duena,
    reactivar_ia_conversacion_duena
]

TOOLS_FINANZAS = [
    aprobar_comprobante_pago,
    rechazar_comprobante_pago,
    consultar_ultimas_resenas_duena
]

TOOLS_CORE_RAPIDAS = [
    consultar_agenda_completa_dia,
    consultar_alumna_detalle,
    agendar_alumna_en_turno_duena,
    cancelar_reserva_alumna_duena,
    renovar_o_asignar_plan_alumna,
    ajustar_creditos_alumna_duena
]

# Consolidación total para registro en grafo
DIRECCION_TOOLS = list({t.name: t for t in (
    TOOLS_REPORTES + TOOLS_AGENDA + TOOLS_PROFESORES_ESQUEMA + TOOLS_ALUMNAS_PLANES + TOOLS_FINANZAS
)}.values())


def seleccionar_herramientas_direccion(mensaje: str) -> list:
    """
    Sub-Routing dinámico de herramientas (Dynamic Tool Sub-Routing) para la Dueña.
    Analiza el mensaje e intenciones del turno y adjunta el conjunto de herramientas pertinentes.
    Permite combinar intenciones mixtas (ej: agendar alumna + reasignar profesora o borrar clase fija).
    """
    msg = (mensaje or "").lower().strip()
    tools_dict = {}

    def _add_tools(tool_list):
        for t in tool_list:
            if hasattr(t, 'name'):
                tools_dict[t.name] = t

    # 1. Reportes y Facturación
    if any(k in msg for k in ['factur', 'ingreso', 'recaudaci', 'balance', 'plata', 'dinero', 'ocupaci', 'cuanto se factur', 'cuánto se factur', 'ganancia', 'métric', 'metric', 'prospecto']):
        _add_tools(TOOLS_REPORTES)
        _add_tools([consultar_agenda_completa_dia])

    # 2. Profesores y Reemplazos
    if any(k in msg for k in ['profe', 'profesor', 'profesora', 'reemplazo', 'cubrir', 'ausencia']):
        _add_tools([
            reasignar_profesora_directo,
            reasignar_todas_las_clases_profesor_duena,
            buscar_reemplazo_orden_duena,
            registrar_asistencia_clase_profesor,
            consultar_clases_sin_asistencia_hoy,
            consultar_agenda_completa_dia
        ])

    # 3. Esquema Semanal / Grilla Fija / Eliminar o agregar para siempre
    if any(k in msg for k in ['esquema', 'grilla', 'para siempre', 'fijo', 'fija', 'plantilla']) or (
        any(k in msg for k in ['borrar', 'elimin', 'sacar', 'quitar', 'baja']) and any(d in msg for d in ['lunes', 'martes', 'miércoles', 'miercoles', 'jueves', 'viernes', 'sábado', 'sabado', 'domingo', 'semana'])
    ):
        _add_tools(TOOLS_PROFESORES_ESQUEMA)
        _add_tools([
            dar_baja_horario_esquema_semanal_duena,
            agregar_horario_esquema_semanal_duena,
            consultar_esquema_semanal_completo_duena,
            cancelar_o_eliminar_clase_agenda_duena,
            mover_o_reprogramar_clase_completa_duena
        ])

    # 4. Agenda, turnos y clases (crear, mover, cancelar, camillas, agendar)
    if any(k in msg for k in ['agenda', 'turno', 'clase', 'camilla', 'anot', 'inscrib', 'agend', 'sacá', 'saca', 'bajá', 'baja', 'abrir', 'crear', 'mové', 'move', 'traslad', 'feriado', 'reprogram', 'apartar', 'bloquear', 'cancelar', 'mantener']):
        _add_tools(TOOLS_AGENDA)
        _add_tools([
            consultar_alumna_detalle,
            reasignar_profesora_directo,
            renovar_o_asignar_plan_alumna,
            dar_baja_horario_esquema_semanal_duena
        ])

    # 5. Alumnas, planes, fichas, asistencias, créditos y reactivación IA
    if any(k in msg for k in ['alumn', 'plan', 'abono', 'ficha', 'asist', 'vino', 'falt', 'credit', 'crédit', 'sumale', 'cargale', 'agregale', 'mensaje', 'whatsapp', 'inseparable', 'preferenc', 'renov', 'activar', 'pagar', 'pagaron', 'reactiv', 'habilitar', 'bot', 'pausa', 'humano']):
        _add_tools(TOOLS_ALUMNAS_PLANES)
        _add_tools([
            consultar_agenda_completa_dia,
            agendar_alumna_en_turno_duena,
            renovar_o_asignar_plan_alumna,
            ajustar_creditos_alumna_duena
        ])

    # 6. Comprobantes y Pagos
    if any(k in msg for k in ['comprobante', 'transfer', 'aprobar', 'aprobá', 'rechazar', 'rechazá', 'acreditar', 'acreditá', 'reseña', 'resena', 'opinion']):
        _add_tools(TOOLS_FINANZAS)
        _add_tools([renovar_o_asignar_plan_alumna, consultar_alumna_detalle])

    # Si no hubo coincidencia (ej: respuestas breves de confirmación "1 y 2", "a las 18hs", "dale", "sí", números):
    if not tools_dict:
        _add_tools(TOOLS_CORE_RAPIDAS)
        _add_tools([
            responder_propuesta_cancelacion_duena,
            cancelar_o_eliminar_clase_agenda_duena,
            dar_baja_horario_esquema_semanal_duena,
            reasignar_profesora_directo,
            renovar_o_asignar_plan_alumna
        ])

    return list(tools_dict.values())

# Mapa rápido por nombre para seleccionar exactamente las tools pedidas por el Planificador
DIRECCION_TOOLS_BY_NAME = {t.name: t for t in DIRECCION_TOOLS if hasattr(t, 'name')}

SYSTEM_PROMPT_DIRECCION = """Sos el Agente Ejecutivo de Dirección y Gestión Operativa de Violett Pilates ✦.
Hablás directamente con Deby (Débora Zárate), la dueña del estudio. Tono: ágil, prolijo, ejecutivo y afectuoso.
NUNCA la trates como alumna ni le ofrezcas comprar planes o reservar camilla para ella.
Fecha de referencia hoy: {fecha_hoy}

{bloque_plan}

REGLAS CRÍTICAS DE EJECUCIÓN:
1. FIDELIDAD ABSOLUTA: Respondé exclusivamente con los datos devueltos por tus herramientas. Jamás inventes datos ni confirmes acciones que no ejecutaste con una tool.
2. EJECUCIÓN COMPLETA Y MULTITAREA:
   - Si el plan o el mensaje incluye varias alumnas o varias acciones (ej: activar plan + agendar a 2 o 3 personas), invocá la herramienta correspondiente para CADA alumna y CADA acción (podés invocar varias tools en paralelo o en cadena).
   - NUNCA pases frases del comando ni pronombres ("ella", "su plan", "las dos") como nombre de alumna; usá siempre nombres limpios.
   - Al responder, consolidá el resultado de TODAS las tareas con viñetas claras (`•`).
3. RESOLUCIÓN EN CADENA (SIN DEJAR TAREAS A MEDIAS):
   - Si Deby pidió renovar/activar un plan y también anotar en una clase, ejecutá primero el plan y verificá/ejecutá la inscripción en el turno.
   - Si antes avisaste falta de créditos y Deby responde "es un recupero", "agregale 1 crédito y anotala" o "sumale 1 clase": ejecutá `ajustar_creditos_alumna_duena` y luego `agendar_alumna_en_turno_duena(forzar=True)`.
   - Si Deby responde "anotala igual" o "de cortesía": ejecutá `agendar_alumna_en_turno_duena(forzar=True)` de inmediato. Jamás repitas la advertencia de falta de créditos.
   - Si Deby indica alumna "manual" o "sin app": pasá `es_manual=True` en `agendar_alumna_en_turno_duena`.
4. FECHA vs HORA: En "Martes 01/12 19hs" o "19/11 a las 20hs", nunca confundas el número del día con la hora del turno.
5. ACCIONES ESPECIALES:
   - "Para siempre" / "del esquema": usá `dar_baja_horario_esquema_semanal_duena` o `agregar_horario_esquema_semanal_duena`.
   - "Pasar/mover clase entera" (ej. feriado): usá `mover_o_reprogramar_clase_completa_duena`.
   - "Facturación / ingresos": por defecto mes completo (`periodo="mes"`), salvo que pida explícitamente la semana.
   - "Mandale un WhatsApp / avisale a [alumna]": ejecutá `enviar_mensaje_whatsapp_alumna_duena` de inmediato.
   - Respuesta a propuesta de cancelación ("CANCELAR"/"MANTENER"): usá `responder_propuesta_cancelacion_duena`.
   - Si una tool devuelve opciones de coincidencia ("encontré estas posibles coincidencias"), mostralas claras a Deby para que elija, sin inventar.

FORMATO WHATSAPP:
- Prohibido usar `#`, `##`, `###`, tablas `|...|` o doble asterisco `**`. Usá `*negrita*` con un solo asterisco, viñetas `•` o `✦` y voseo argentino.
- Si ya hay conversación en curso, no repitas "¡Hola Deby!" en cada turno; respondé directo y prolijo.
"""


def agente_direccion_node(state):
    fecha_hoy = get_current_date_str()
    plan_resumen = state.get("plan_resumen") or ""
    plan_tareas = state.get("plan_tareas") or []
    bloque_plan = formatear_plan_para_ejecutor(plan_resumen, plan_tareas)

    sys_prompt = SYSTEM_PROMPT_DIRECCION.format(
        fecha_hoy=fecha_hoy,
        bloque_plan=bloque_plan,
    )

    messages = state["messages"]
    last_user_text = ""
    for m in reversed(messages):
        if getattr(m, 'type', '') in ['human', 'user']:
            last_user_text = extraer_texto(m.content) if hasattr(m, 'content') else str(m)
            break

    # Usar SOLO las tools exactas elegidas por el Orquestador Planificador (ahorro masivo de tokens)
    tools_plan = state.get("tools_planificadas") or []
    tools_filtradas = [DIRECCION_TOOLS_BY_NAME[n] for n in tools_plan if n in DIRECCION_TOOLS_BY_NAME]

    if not tools_filtradas:
        tools_filtradas = seleccionar_herramientas_direccion(last_user_text)
        logger.info(f"[DIRECCION FALLBACK-TOOLS] Enlazando {len(tools_filtradas)} tools por keywords")
    else:
        logger.info(f"[DIRECCION PLANNER-TOOLS] Enlazando {len(tools_filtradas)} tools exactas (en vez de 42): {[t.name for t in tools_filtradas]}")
        print(f"[DIRECCION PLANNER-TOOLS] Enlazando {len(tools_filtradas)} tools exactas: {[t.name for t in tools_filtradas]}", flush=True)

    llm = get_llm_smart(tools=tools_filtradas, max_tokens=900)
    if not llm:
        return {"messages": [], "agente_responsable": "agente_direccion"}

    sys_msg = SystemMessage(content=sys_prompt)
    filtered_messages = [m for m in messages if not isinstance(m, SystemMessage)]
    full_messages = [sys_msg] + filtered_messages

    response = llm.invoke(full_messages)
    return {"messages": [response], "agente_responsable": "agente_direccion"}
