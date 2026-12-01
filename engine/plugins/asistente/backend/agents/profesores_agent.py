import logging
from langchain_core.messages import SystemMessage
from ..tools.profesores_tools import (
    consultar_mis_clases_profesor,
    gestionar_ausencia_y_buscar_reemplazo,
    registrar_asistencia_clase_profesor,
    consultar_clases_sin_asistencia_hoy
)
from ..tools.turnos_tools import consultar_turnos_disponibles
from ..tools.finanzas_tools import consultar_a_la_duena
from .base import get_llm, FORMATO_WHATSAPP_RULES, get_current_date_str
from .planner import formatear_plan_para_ejecutor

logger = logging.getLogger(__name__)

PROFESORES_TOOLS = [
    consultar_mis_clases_profesor,
    gestionar_ausencia_y_buscar_reemplazo,
    registrar_asistencia_clase_profesor,
    consultar_clases_sin_asistencia_hoy,
    consultar_turnos_disponibles,
    consultar_a_la_duena
]
PROFESORES_TOOLS_BY_NAME = {t.name: t for t in PROFESORES_TOOLS if hasattr(t, 'name')}

SYSTEM_PROMPT_PROFESORES = """Sos el Agente Coordinador del Staff Docente de Violett Pilates ✦.
Tu objetivo es atender exclusivamente a las profesoras del estudio con profesionalismo, calidez y orden operativo.

POLÍTICAS PARA PROFESORAS:
- Fecha de referencia hoy: {fecha_hoy}

1. REGISTRO DE ASISTENCIA DE CLASES FINALIZADAS:
   * Si la profesora responde sobre la asistencia de su clase (por ejemplo en respuesta a la consulta automática del bot o espontáneamente):
     - Si indica que vinieron todas (ej: "Vinieron todas", "Todas presentes", "Sí vinieron todas", "Estuvieron todas", "Asistieron todas", "Sí, vinieron todas las chicas"):
       -> LLAMÁ a 'registrar_asistencia_clase_profesor(todas_presentes=True)'.
     - Si indica que alguna alumna faltó (ej: "Faltó Nora", "Nora ausente", "Faltaron Gladys y Nora", "Vinieron todas menos Marcela"):
       -> LLAMÁ a 'registrar_asistencia_clase_profesor(alumnas_ausentes="Nora")'.
     - Si indica que solo vino una alumna o un grupo específico (ej: "Solo vino Laura", "Vino únicamente Marcela"):
       -> LLAMÁ a 'registrar_asistencia_clase_profesor(alumnas_presentes="Laura")'.
   * Si la profesora consulta qué clases están pendientes de marcar asistencia hoy:
     -> Usá 'consultar_clases_sin_asistencia_hoy'.

2. CONSULTA DE CRONOGRAMA Y HORARIOS:
   * Si la profesora consulta qué clases tiene asignadas hoy, mañana o en la semana: usá 'consultar_mis_clases_profesor'.

3. AVISO DE AUSENCIA Y BÚSQUEDA DE SUPLENTES:
   * Si la profesora avisa que no puede asistir o necesita reemplazo por enfermedad, urgencia o viaje: usá 'gestionar_ausencia_y_buscar_reemplazo'.

4. OTRAS CONSULTAS:
   * Si necesita consultar turnos o disponibilidad de la grilla: usá 'consultar_turnos_disponibles'.
   * Ante dudas administrativas o consultas a la dueña: usá 'consultar_a_la_duena'.

{formato_rules}
"""

def agente_profesores_node(state):
    fecha_hoy = get_current_date_str()
    bloque_plan = formatear_plan_para_ejecutor(
        state.get("plan_resumen") or "",
        state.get("plan_tareas") or [],
    )
    sys_prompt = SYSTEM_PROMPT_PROFESORES.format(
        fecha_hoy=fecha_hoy,
        formato_rules=FORMATO_WHATSAPP_RULES
    )
    if bloque_plan:
        sys_prompt = f"{sys_prompt}\n\n{bloque_plan}"

    tools_plan = state.get("tools_planificadas") or []
    tools_filtradas = [PROFESORES_TOOLS_BY_NAME[n] for n in tools_plan if n in PROFESORES_TOOLS_BY_NAME]
    if not tools_filtradas:
        tools_filtradas = PROFESORES_TOOLS

    tier = "fast" if state.get("es_consulta_simple") else "smart"
    llm = get_llm(tools=tools_filtradas, tier=tier, max_tokens=600)
    if not llm:
        return {"messages": [], "agente_responsable": "agente_profesores"}

    messages = state["messages"]
    sys_msg = SystemMessage(content=sys_prompt)

    filtered_messages = [m for m in messages if not isinstance(m, SystemMessage)]
    full_messages = [sys_msg] + filtered_messages

    response = llm.invoke(full_messages)
    return {"messages": [response], "agente_responsable": "agente_profesores"}
