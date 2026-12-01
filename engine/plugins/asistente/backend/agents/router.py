import re
import logging
from .base import get_llm, extraer_texto

logger = logging.getLogger(__name__)

KEYWORDS_HUMANO = [
    r'\b(hablar|comunicar\w*|pasame|atenci[oó]n|charlar|contactar)\b.*?\b(persona|humano|recepcion\w*|alguien|deby|d[eé]bora|real)\b',
    r'\b(queja|reclamo|inconform\w+|disconform\w+|inconveniente)\b',
    r'\b(quiero|necesito)\s+(hablar\s+con\s+)?(una\s+persona|alguien|un\s+humano)\b',
    r'\bno\s+quiero\s+(un\s+|el\s+)?bot\b',
    r'\bpersona\s+real\b',
    r'\bhumano\b',
    r'\batenci[oó]n\s+al\s+cliente\b'
]

KEYWORDS_TURNOS = [
    r'\bturnos?\b', r'\bhorarios?\b', r'\bdisponib', r'\bcamillas?\b',
    r'\banotarme?\b', r'\breserv\w+', r'\bcancelo?\b', r'\bcancelar?\b',
    r'\breprogram\w+', r'\bmañana\b', r'\bhoy\b', r'\blunes\b', r'\bmartes\b',
    r'\bmi[eé]rcoles\b', r'\bjueves\b', r'\bviernes\b', r'\bs[aá]bado\b',
    r'\bagendad\w+', r'\bcupos?\b', r'\blugares?\b', r'\basist\w+', r'\bclases? tomadas?\b'
]

KEYWORDS_FINANZAS = [
    r'\bprecios?\b', r'\bcu[aá]nto (sale|cuesta)\b', r'\bvalor\b', r'\bcosto\b',
    r'\bplanes?\b', r'\babonos?\b', r'\bpagar?\b', r'\bpagos?\b',
    r'\btransfer\w+', r'\balias\b', r'\bcbu\b', r'\bcvu\b',
    r'\bcomprobantes?\b', r'\bcu[aá]ntas clases me quedan\b',
    r'\bcr[eé]ditos?\b', r'\bvencimiento\b'
]

KEYWORDS_PROFESORES = [
    r'\bmis clases\b', r'\bno puedo asistir\b', r'\bausencia\b',
    r'\bcubrir\b', r'\breemplazo\b', r'\bprofe\b',
    r'\basist\w+', r'\bvinieron\b', r'\bvino\b', r'\bpresentes?\b',
    r'\bausentes?\b', r'\bfalt[oó]\b', r'\btodas\b', r'\btodos\b'
]

KEYWORDS_DIRECCION = [
    r'\baprobar\b', r'\brechazar\b', r'\breporte\b', r'\bfacturaci[oó]n\b',
    r'\bocupaci[oó]n\b', r'\boptimizar\b', r'\bfusionar\b', r'\bmadre e hija\b',
    r'\binseparables?\b', r'\bprospectos?\b', r'\bm[eé]tricas?\b', r'\bpon[eé] a\b',
    r'\bsac[aá] a\b',
    r'\brenov\w+', r'\bcargale\b', r'\basignale\b', r'\bagregale\b',
    r'\banot[aá]\b', r'\banotale\b', r'\binscrib[ií]\b', r'\bcancelale\b',
    r'\babon[oó]\b', r'\bpag[oó]\b', r'\bplan nuevo\b', r'\bcu[aá]ntas clases le quedan\b',
    r'\bcrear\b', r'\bcre[aá]\b', r'\babrir\b', r'\babr[ií]\b', r'\bnueva clase\b', r'\bnuevo turno\b',
    r'\bagregar una clase\b', r'\bagreg[aá] una clase\b',
    r'\bagenda\b', r'\bqui[eé]nes vienen\b', r'\bficha\b', r'\balumna\b', r'\balumnas\b', r'\basist\w+', r'\bclases? tomadas?\b', r'\bqui[eé]nes (vinieron|estuvieron|asistieron)\b',
    r'\bmes entero\b', r'\btodo el mes\b', r'\bdel mes\b', r'\bde este mes\b',
    r'\bde la semana\b', r'\bingresos?\b', r'\brecaudaci[oó]n\b', r'\bbalance\b',
    r'\bcu[aá]nto (se factur[oó]|entr[oó]|ingres[oó]|se cobr[oó]|ganamos)\b',
    r'\bno de una semana\b', r'\bplata\b', r'\bdinero\b',
    r'\benero\b', r'\bfebrero\b', r'\bmarzo\b', r'\babril\b', r'\bmayo\b', r'\bjunio\b',
    r'\bjulio\b', r'\bagosto\b', r'\bseptiembre\b', r'\boctubre\b', r'\bnoviembre\b', r'\bdiciembre\b'
]

def clasificar_intencion_fast(texto: str, rol: str) -> str:
    """
    Clasificador heurístico ultra-rápido (0ms de latencia).
    """
    t = texto.lower().strip()

    # Si es la dueña (Deby): SIEMPRE a DIRECCIÓN ejecutiva (salvo saludo puramente social)
    if rol == 'DUENA':
        es_solo_saludo = any(t == s for s in ['hola', 'buenas', 'buen dia', 'buen día', 'buenas tardes', 'buenas noches', 'que tal', 'qué tal', 'hola!'])
        if es_solo_saludo:
            return 'agente_recepcionista'
        return 'agente_direccion'

    # Si es profesor: SIEMPRE a AGENTE_PROFESORES (salvo saludo puramente social)
    if rol == 'PROFESOR':
        es_solo_saludo = any(t == s for s in ['hola', 'buenas', 'buen dia', 'buen día', 'buenas tardes', 'buenas noches', 'que tal', 'qué tal', 'hola!'])
        if es_solo_saludo:
            return 'agente_recepcionista'
        return 'agente_profesores'

    # Solicitud de atención humana, queja o persona real (Alumnas y prospectos)
    for pattern in KEYWORDS_HUMANO:
        if re.search(pattern, t):
            return 'agente_recepcionista'

    # Turnos & Reservas (Alumnas y prospectos)
    for pattern in KEYWORDS_TURNOS:
        if re.search(pattern, t):
            return 'agente_turnos'

    # Finanzas & Pagos (Alumnas y prospectos)
    for pattern in KEYWORDS_FINANZAS:
        if re.search(pattern, t):
            return 'agente_finanzas'

    # Profesores
    for pattern in KEYWORDS_PROFESORES:
        if re.search(pattern, t):
            return 'agente_profesores'

    # Saludos o consultas generales
    return 'agente_recepcionista'

def router_node(state):
    """
    Nodo Orquestador Planificador (Plan-and-Execute):
    1. Intenta el Planificador IA ligero (con Fast-Path de 0 tokens para saludos y botones exactos).
    2. Descompone pedidos compuestos en una checklist de tareas y selecciona solo las tools exactas.
    3. Si no hay LLM disponible o falla la planificación, degrada limpiamente al clasificador heurístico.
    """
    messages = state["messages"]
    last_user_msg = ""
    for m in reversed(messages):
        if getattr(m, 'type', '') in ['human', 'user']:
            last_user_msg = extraer_texto(m.content) if hasattr(m, 'content') else str(m)
            break

    rol = state.get("rol", "PROSPECTO")
    alumna_activa = state.get("alumna_activa_nombre") or ""

    # 1. Orquestador Planificador con IA (incluye Fast-Path de 0 tokens)
    try:
        from .planner import planificar_orquestacion
        from .direccion_agent import DIRECCION_TOOLS
        valid_duena = {t.name for t in DIRECCION_TOOLS if hasattr(t, 'name')}
        plan = planificar_orquestacion(
            last_user_msg=last_user_msg,
            rol=rol,
            messages=messages,
            alumna_activa_nombre=alumna_activa,
            valid_duena_names=valid_duena,
        )
        if plan and plan.get("target_agent"):
            target = plan["target_agent"]
            logger.info(
                f"[ORQUESTADOR MULTI-AGENTE] '{last_user_msg[:45]}' -> {target} "
                f"(Rol: {rol} | Tareas: {len(plan.get('plan_tareas', []))} | Tools: {plan.get('tools_planificadas', [])})"
            )
            return {
                "target_agent": target,
                "next_node": target,
                "plan_resumen": plan.get("plan_resumen", ""),
                "plan_tareas": plan.get("plan_tareas", []),
                "tools_planificadas": plan.get("tools_planificadas", []),
                "es_consulta_simple": plan.get("es_consulta_simple", False),
            }
    except Exception as ex_plan:
        logger.warning(f"[ORQUESTADOR PLANNER ERROR] Degradando a heurística: {ex_plan}")

    # 2. Respaldo heurístico determinístico si el planificador no pudo ejecutarse
    target = clasificar_intencion_fast(last_user_msg, rol)

    if rol == 'DUENA' and target == 'agente_recepcionista' and len(messages) > 1:
        mensajes_previos = messages[:-1]
        for m in reversed(mensajes_previos[-4:]):
            prev_txt = extraer_texto(getattr(m, 'content', '')).lower()
            if any(k in prev_txt for k in ['facturaci', 'resumen ejecutivo', 'ingresos', 'ocupaci', 'reporte']):
                if any(k in last_user_msg.lower() for k in ['mes', 'semana', 'octubre', 'noviembre', 'todo', 'entero', 'no de', 'resumen', 'dame', 'pasame']):
                    target = 'agente_direccion'
                    break

    logger.info(f"[ORQUESTADOR HEURISTICO] Mensaje: '{last_user_msg[:40]}...' -> Derivado a: {target} (Rol: {rol})")
    print(f"[ORQUESTADOR HEURISTICO] Derivado a: {target} (Rol: {rol})", flush=True)

    return {
        "target_agent": target,
        "next_node": target,
        "plan_resumen": "",
        "plan_tareas": [],
        "tools_planificadas": [],
        "es_consulta_simple": False,
    }
