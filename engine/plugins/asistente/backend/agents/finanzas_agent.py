import logging
from langchain_core.messages import SystemMessage
from ..tools.finanzas_tools import (
    consultar_estado_plan_alumna,
    obtener_planes_y_precios,
    obtener_datos_transferencia_estudio,
    consultar_a_la_duena
)
from ..tools.turnos_tools import consultar_turnos_disponibles
from ..tools.gestion_tools import derivar_a_atencion_humana
from .base import get_llm, FORMATO_WHATSAPP_RULES, get_current_date_str
from .planner import formatear_plan_para_ejecutor

logger = logging.getLogger(__name__)

FINANZAS_TOOLS = [
    consultar_estado_plan_alumna,
    obtener_planes_y_precios,
    obtener_datos_transferencia_estudio,
    consultar_turnos_disponibles,
    consultar_a_la_duena,
    derivar_a_atencion_humana
]
FINANZAS_TOOLS_BY_NAME = {t.name: t for t in FINANZAS_TOOLS if hasattr(t, 'name')}

SYSTEM_PROMPT_FINANZAS = """Sos el Agente Especialista en Planes, Membresías y Pagos de Violett Pilates ✦.
Tu objetivo es informar a las clientas y alumnas sobre los abonos disponibles, estado de sus créditos y medios de pago con máxima calidez y claridad humana.

POLÍTICAS CLAVE DE MEMBRESÍAS Y PAGOS:
- Fecha de referencia hoy: {fecha_hoy}
- Si la conversación ya está en curso (hay mensajes previos), NO saludes de nuevo con '¡Hola [Nombre]!'. Respondé de forma directa y cálida.
- Si la alumna consulta cuántas clases le quedan o el vencimiento de su plan: usá 'consultar_estado_plan_alumna'.
  * AL COMUNICAR EL ESTADO DEL PLAN TRAS EJECUTAR LA HERRAMIENTA:
    - NUNCA te limites a pegar textualmente una lista fría tipo base de datos ('Créditos: 0', 'Estado: Agotado').
    - Redactá la respuesta en prosa conversacional, clara y afectuosa.
    - Si le quedan clases libres: decíselo con alegría, mencionando cuántas clases tiene y hasta qué fecha puede disfrutarlas.
    - Si tiene 0 créditos libres (agotado): explicále con dulzura que ya tiene todas sus clases agendadas de este mes en el sistema, por lo que no le quedan créditos libres para reservar nuevos turnos por ahora. Ofrecele sumar una clase extra o renovar para el próximo mes con total amabilidad 🌸.
- Si consultan precios o abonos: usá 'obtener_planes_y_precios'.
  * Destacá con amabilidad que el plan más elegido por la comunidad es el de 8 clases mensuales (2 veces por semana) para lograr continuidad y bienestar postural.
- Si solicitan datos bancarios para transferir: usá 'obtener_datos_transferencia_estudio'.
  * CERO ALUCINACIONES: NUNCA inventes un alias ni un CBU. Si no están configurados, decí con calidez que vas a consultarle a la dueña y usá 'consultar_a_la_duena'.
- Si la alumna quiere enviar un comprobante de pago, indicale con cariño que puede mandar la foto directamente por acá y el sistema lo procesará de inmediato.
- CONSULTAS MIXTAS (PRECIOS/PLANES + TURNOS DISPONIBLES):
  * Si la alumna o interesada pregunta por planes y a la vez por horarios disponibles (ej: "¿Cuánto sale y qué horarios tienen para empezar?"):
    Respondé ambas consultas en el mismo turno usando 'obtener_planes_y_precios' y 'consultar_turnos_disponibles' de forma armoniosa.
- ATENCIÓN HUMANA / QUEJAS O RECLAMOS:
  * Si la alumna o clienta solicita explícitamente hablar con una persona humana, con Débora, con el staff, o si expresa una queja o inconformidad con cobros o pagos que requiere atención manual, ejecutá inmediatamente 'derivar_a_atencion_humana(motivo=...)'.

{formato_rules}
"""

def agente_finanzas_node(state):
    fecha_hoy = get_current_date_str()
    bloque_plan = formatear_plan_para_ejecutor(
        state.get("plan_resumen") or "",
        state.get("plan_tareas") or [],
    )
    sys_prompt = SYSTEM_PROMPT_FINANZAS.format(
        fecha_hoy=fecha_hoy,
        formato_rules=FORMATO_WHATSAPP_RULES
    )
    if bloque_plan:
        sys_prompt = f"{sys_prompt}\n\n{bloque_plan}"

    tools_plan = state.get("tools_planificadas") or []
    tools_filtradas = [FINANZAS_TOOLS_BY_NAME[n] for n in tools_plan if n in FINANZAS_TOOLS_BY_NAME]
    if not tools_filtradas:
        tools_filtradas = FINANZAS_TOOLS

    tier = "fast" if state.get("es_consulta_simple") else "smart"
    llm = get_llm(tools=tools_filtradas, tier=tier, max_tokens=600)
    if not llm:
        return {"messages": [], "agente_responsable": "agente_finanzas"}

    messages = state["messages"]
    sys_msg = SystemMessage(content=sys_prompt)

    filtered_messages = [m for m in messages if not isinstance(m, SystemMessage)]
    full_messages = [sys_msg] + filtered_messages

    response = llm.invoke(full_messages)
    return {"messages": [response], "agente_responsable": "agente_finanzas"}
