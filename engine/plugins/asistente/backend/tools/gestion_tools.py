import datetime
import logging
import re
import difflib
import unicodedata
from django.utils import timezone
from django.db import transaction
from django.db.models import Q
from langchain_core.tools import tool

from core.models import Usuario, Turno, Reserva, Clase
from .profesores_tools import resolver_fecha, resolver_hora, obtener_profesor_de_turno

logger = logging.getLogger(__name__)

# Almacén en memoria y sesión de las últimas coincidencias para Human-in-the-loop y contexto
_ULTIMAS_COINCIDENCIAS_ALUMNAS = []
_ULTIMA_ALUMNA_ACTIVA = None
_CONVERSACION_ACTIVA = None

def set_conversacion_activa(conversacion):
    """Sincroniza la conversación actual y restaura la alumna activa desde su metadata en BD"""
    global _CONVERSACION_ACTIVA, _ULTIMA_ALUMNA_ACTIVA
    _CONVERSACION_ACTIVA = conversacion
    if conversacion and getattr(conversacion, 'metadata', None):
        alumna_meta = conversacion.metadata.get('alumna_activa')
        if alumna_meta and isinstance(alumna_meta, dict):
            u_id = alumna_meta.get('id')
            if u_id:
                try:
                    from core.models import Usuario
                    u = Usuario.objects.filter(id=u_id).first()
                    if u:
                        _ULTIMA_ALUMNA_ACTIVA = u
                except Exception:
                    pass

def registrar_alumna_activa(alumna):
    global _ULTIMA_ALUMNA_ACTIVA, _CONVERSACION_ACTIVA
    if alumna:
        _ULTIMA_ALUMNA_ACTIVA = alumna
        if _CONVERSACION_ACTIVA and hasattr(_CONVERSACION_ACTIVA, 'metadata'):
            try:
                nom = f"{alumna.nombre} {alumna.apellido}".strip()
                if not isinstance(_CONVERSACION_ACTIVA.metadata, dict):
                    _CONVERSACION_ACTIVA.metadata = {}
                _CONVERSACION_ACTIVA.metadata['alumna_activa'] = {
                    'id': str(alumna.id),
                    'nombre': nom
                }
                _CONVERSACION_ACTIVA.save(update_fields=['metadata'])
            except Exception as e:
                logger.warning(f"No se pudo persistir alumna_activa en metadata: {e}")

def get_ultima_alumna_activa():
    global _ULTIMA_ALUMNA_ACTIVA
    return _ULTIMA_ALUMNA_ACTIVA

def get_ultimas_coincidencias_alumnas():
    global _ULTIMAS_COINCIDENCIAS_ALUMNAS
    return list(_ULTIMAS_COINCIDENCIAS_ALUMNAS)

def get_conversacion_activa():
    global _CONVERSACION_ACTIVA
    return _CONVERSACION_ACTIVA

def buscar_usuario_por_telefono(phone_str: str):
    """
    Busca un usuario por número de teléfono de forma tolerante a formatos
    (con o sin código de país 549, 11, espacios, guiones o prefijos locales).
    """
    if not phone_str:
        return None
    try:
        from core.models import Usuario
        clean_digits = re.sub(r'\D', '', str(phone_str))
        if not clean_digits:
            return None

        # 1. Búsqueda exacta
        u = Usuario.objects.filter(telefono__iexact=str(phone_str).strip()).first()
        if u:
            return u
        u = Usuario.objects.filter(telefono__iexact=clean_digits).first()
        if u:
            return u

        # 2. Búsqueda por últimos 8 dígitos
        if len(clean_digits) >= 8:
            u8 = clean_digits[-8:]
            u = Usuario.objects.filter(telefono__icontains=u8).first()
            if u:
                return u

        # 3. Comparación dígito a dígito con todos los usuarios
        for cand in Usuario.objects.exclude(telefono__isnull=True).exclude(telefono=''):
            c_digits = re.sub(r'\D', '', cand.telefono)
            if not c_digits or len(c_digits) < 6:
                continue
            if c_digits == clean_digits:
                return cand
            if clean_digits.endswith(c_digits) or cand_digits.endswith(clean_digits):
                return cand
            if len(c_digits) >= 7 and len(clean_digits) >= 7 and c_digits[-7:] == clean_digits[-7:]:
                return cand
    except Exception as e:
        logger.warning(f"Error en buscar_usuario_por_telefono: {e}")
    return None

VERBOS_Y_STOPWORDS_GESTION = {
    'agregale', 'agregále', 'agrégale', 'agregarle', 'agrega', 'agregá', 'agregar',
    'sumale', 'súmale', 'sumarle', 'suma', 'sumá', 'sumar',
    'cargale', 'cárgale', 'cargarle', 'carga', 'cargá', 'cargar',
    'asignale', 'asígnale', 'asignarle', 'asigna', 'asigná', 'asignar',
    'renovale', 'renóvale', 'renovarle', 'renova', 'renová', 'renovar',
    'anotale', 'anótale', 'anotarle', 'anota', 'anotá', 'anotar',
    'agendale', 'agéndale', 'agendarle', 'agenda', 'agendá', 'agendar',
    'sacale', 'sácale', 'sacarle', 'saca', 'sacá', 'sacar',
    'desanota', 'desanotá', 'desanotale',
    'ponele', 'ponéle', 'pónele', 'pone', 'poné', 'poner', 'ponerle',
    'dale', 'darle', 'dame',
    'mas', 'más', 'que', 'q',
    'plan', 'planes', 'abono', 'abonos', 'clase', 'clases', 'credito', 'creditos', 'crédito', 'créditos',
    'su', 'sus', 'el', 'la', 'los', 'las', 'un', 'una', 'unos', 'unas', 'al', 'del', 'a', 'de', 'para', 'en', 'por', 'con',
    'hoy', 'mañana', 'sabado', 'sábado', 'lunes', 'martes', 'miercoles', 'miércoles', 'jueves', 'viernes',
    'hs', 'horas',
    'manual', 'manuales', 'app', 'la app', 'sin', 'cuenta', 'invitada', 'externa', 'prueba', 'alumna', 'alumnas', 'cliente', 'chica', 'persona'
}


def normalizar_hora_str(hora_str: str, texto_completo: str = "") -> str:
    """
    Normaliza expresiones como '5', 'a las 5', '5 de la tarde', '17', '17hs', '17:00', '15;30', '15.30' a '17:00' o '15:30'.
    Mantiene compatibilidad con horarios matutinos (08:00, 09:00, 10:00, 11:00) y vespertinos (15:00..21:00).
    """
    texto = (str(hora_str) + " " + str(texto_completo)).lower()
    
    # 1. Formato explícito HH:MM, HH;MM, HH.MM (con o sin 'hs')
    m_hhmm = re.search(r'\b([01]?\d|2[0-3])[:;.]([0-5]\d)', str(hora_str))
    if not m_hhmm:
        m_hhmm = re.search(r'\b([01]?\d|2[0-3])[:;.]([0-5]\d)', texto)
    if m_hhmm:
        h = int(m_hhmm.group(1))
        m = int(m_hhmm.group(2))
        return f"{h:02d}:{m:02d}"

    # 2. Extraer número
    m_num = re.search(r'\b(\d{1,2})\b', str(hora_str))
    if not m_num:
        m_num = re.search(r'\b(?:a\s+las?|las?)\s*(\d{1,2})\b', texto)

    if m_num:
        val = int(m_num.group(1))
        es_tarde = any(k in texto for k in ['tarde', 'pm', 'p.m.', 'noche'])
        if (es_tarde or val in [1, 2, 3, 4, 5, 6, 7]) and val <= 12:
            val += 12
        return f"{val:02d}:00"

    return "18:00"

def normalizar_texto_fonetico(texto: str) -> str:
    """Elimina acentos, diacríticos y reduce repeticiones para tolerar audios y ortografía"""
    if not texto:
        return ""
    nfkd = unicodedata.normalize('NFKD', str(texto).lower())
    sin_tildes = "".join([c for c in nfkd if not unicodedata.combining(c)])
    # Reducir repetición de letras consecutivas (ej: marzzuck -> marzuk, laaaaila -> laila)
    sin_rep = re.sub(r'(.)\1+', r'\1', sin_tildes)
    return sin_rep.strip()

def formatear_opciones_human_in_the_loop(query: str, candidatas: list, accion_desc: str = "") -> str:
    """Genera una respuesta profesional con lista numerada para que Deby elija la alumna correcta"""
    lineas = [f"✦ Deby, encontré estas posibles coincidencias para '*{query}*':\n"]
    for idx, u in enumerate(candidatas, 1):
        tel_str = f" • Tel: ...{u.telefono[-4:]}" if u.telefono and len(u.telefono) >= 4 else ""
        abono_str = ""
        try:
            from plugins.membresias.backend.models import Suscripcion
            sub = Suscripcion.objects.filter(usuario=u, estado__in=['ACTIVO', 'AGOTADO']).first()
            if sub and sub.plan:
                abono_str = f" • Abono: {sub.plan.nombre} ({sub.clases_restantes} clases)"
        except Exception:
            pass
        lineas.append(f"{idx}. *{u.nombre} {u.apellido}*{tel_str}{abono_str}")
    
    accion_txt = f" para {accion_desc}" if accion_desc else ""
    lineas.append(f"\n¿Te referías a alguna de ellas? Podés indicarme el número (ej: *\"la 1\"*) o el nombre completo y continúo{accion_txt}.")
    lineas.append(f"💡 O si es una alumna nueva / sin app (de manera manual), decime *\"anotala manual\"* y la agendo directamente en la camilla.")
    return "\n".join(lineas)

def buscar_alumna_flexible(query: str):
    """
    Busca una alumna por nombre, apellido o teléfono de manera tolerante a mayúsculas, acentos
    y errores de tipeo o transcripción de audios (Fuzzy Matching).
    Retorna (alumna_encontrada, lista_coincidencias, error_str).
    """
    global _ULTIMAS_COINCIDENCIAS_ALUMNAS
    _ULTIMAS_COINCIDENCIAS_ALUMNAS = []

    q_clean = query.strip()
    if not q_clean:
        activa = get_ultima_alumna_activa()
        if activa:
            _ULTIMAS_COINCIDENCIAS_ALUMNAS = [activa]
            return activa, [activa], None
        return None, [], "No se especificó el nombre o teléfono de la alumna."

    # 1. Si es búsqueda por número de teléfono
    solo_num = re.sub(r'\D', '', q_clean)
    if len(solo_num) >= 6:
        ultimos = solo_num[-8:]
        qs = Usuario.objects.filter(telefono__icontains=ultimos)
        if qs.count() == 1:
            u = qs.first()
            registrar_alumna_activa(u)
            _ULTIMAS_COINCIDENCIAS_ALUMNAS = [u]
            return u, [u], None
        elif qs.count() > 1:
            _ULTIMAS_COINCIDENCIAS_ALUMNAS = list(qs)
            return None, list(qs), "multiples"

    # 2. Descartar verbos de orden, números y stopwords para aislar nombres propios
    tokens_reales = [
        p for p in re.findall(r'[a-zA-ZáéíóúÁÉÍÓÚñÑüÜ]+', q_clean)
        if p.lower() not in VERBOS_Y_STOPWORDS_GESTION and len(p) >= 2
    ]

    # Si no hay tokens reales de nombre (ej: "Agrégale a su plan 4 clases", "su plan", "a su plan", "renovale")
    if not tokens_reales:
        activa = get_ultima_alumna_activa()
        if activa:
            logger.info(f"[ASISTENTE CONTEXTO] Usando alumna activa en contexto: {activa.nombre} {activa.apellido}")
            _ULTIMAS_COINCIDENCIAS_ALUMNAS = [activa]
            return activa, [activa], None
        return None, [], "No identifiqué a qué alumna te referís. ¿Me pasás su nombre o apellido?"

    # 3. Búsqueda exacta / subcadena en base de datos usando tokens limpios
    palabras = tokens_reales
    filtro = Q()
    for p in palabras:
        filtro |= Q(nombre__icontains=p) | Q(apellido__icontains=p) | Q(email__icontains=p)

    qs = list(Usuario.objects.filter(filtro).exclude(rol='PROFESOR').distinct())
    # Priorizar perfiles que tienen teléfono válido y están activos (evita perfiles duplicados o fantasmas sin contacto)
    qs.sort(key=lambda x: (
        1 if (getattr(x, 'telefono', None) and len(re.sub(r'\D', '', str(x.telefono))) >= 6) else 0,
        1 if getattr(x, 'is_active', True) else 0
    ), reverse=True)

    # Coincidencia directa
    if len(qs) == 1:
        u = qs[0]
        registrar_alumna_activa(u)
        _ULTIMAS_COINCIDENCIAS_ALUMNAS = [u]
        return u, [u], None
    elif len(qs) > 1:
        # Priorizar si una tiene el nombre completo exacto
        nombre_buscado_clean = " ".join(tokens_reales).lower()
        for u in qs:
            nom_comp = f"{u.nombre} {u.apellido}".lower()
            if nombre_buscado_clean == nom_comp or (nombre_buscado_clean in nom_comp and len(palabras) > 1):
                registrar_alumna_activa(u)
                _ULTIMAS_COINCIDENCIAS_ALUMNAS = [u]
                return u, [u], None

        # Prioridad de contexto inmediato: si entre las candidatas está la alumna activa, seleccionarla directamente
        activa = get_ultima_alumna_activa()
        if activa and any(u.id == activa.id for u in qs):
            for u in qs:
                if u.id == activa.id:
                    registrar_alumna_activa(u)
                    _ULTIMAS_COINCIDENCIAS_ALUMNAS = [u]
                    return u, [u], None

        _ULTIMAS_COINCIDENCIAS_ALUMNAS = qs
        return None, qs, "multiples"

    # 4. Fuzzy Matching fonético / ortográfico (difflib SequenceMatcher)
    # Especial para audios mal transcriptos o errores tipográficos (ej: 'marzuk' -> 'Marzzuck')
    q_norm = normalizar_texto_fonetico(" ".join(tokens_reales))
    todos_usuarios = list(Usuario.objects.exclude(rol='PROFESOR'))
    candidatos_con_score = []

    for u in todos_usuarios:
        nombre_u = u.nombre or ""
        apellido_u = u.apellido or ""
        full_u = f"{nombre_u} {apellido_u}".strip()
        
        fn = normalizar_texto_fonetico(full_u)
        an = normalizar_texto_fonetico(apellido_u)
        nn = normalizar_texto_fonetico(nombre_u)

        s_full = difflib.SequenceMatcher(None, q_norm, fn).ratio()
        s_ape = difflib.SequenceMatcher(None, q_norm, an).ratio()
        s_nom = difflib.SequenceMatcher(None, q_norm, nn).ratio()

        s_palabras = 0
        if len(palabras) > 1:
            for p in palabras:
                p_norm = normalizar_texto_fonetico(p)
                s_p = max(
                    difflib.SequenceMatcher(None, p_norm, an).ratio(),
                    difflib.SequenceMatcher(None, p_norm, nn).ratio()
                )
                if s_p > s_palabras:
                    s_palabras = s_p

        best_score = max(s_full, s_ape, s_nom, s_palabras)

        if best_score >= 0.58:
            candidatos_con_score.append((best_score, u))

    candidatos_con_score.sort(key=lambda x: x[0], reverse=True)

    if not candidatos_con_score:
        return None, [], f"No encontré ninguna alumna registrada con '{q_clean}' en el sistema."

    # Si hay un match con score muy alto (>= 0.88), tomarlo directo
    if candidatos_con_score[0][0] >= 0.88:
        u = candidatos_con_score[0][1]
        registrar_alumna_activa(u)
        _ULTIMAS_COINCIDENCIAS_ALUMNAS = [u]
        return u, [u], None

    # Al ser coincidencia difusa, devolvemos hasta 4 candidatas para Human-in-the-loop
    top_candidatos = [u for score, u in candidatos_con_score[:4]]
    activa = get_ultima_alumna_activa()
    if activa and any(u.id == activa.id for u in top_candidatos):
        for u in top_candidatos:
            if u.id == activa.id:
                registrar_alumna_activa(u)
                _ULTIMAS_COINCIDENCIAS_ALUMNAS = [u]
                return u, [u], None
    _ULTIMAS_COINCIDENCIAS_ALUMNAS = top_candidatos
    return None, top_candidatos, "multiples"


@tool
def renovar_o_asignar_plan_alumna(nombre_o_tel_alumna: str, nombre_o_clases_plan: str = "") -> str:
    """
    Comando exclusivo de la dueña (Deby) para renovar o cargar un abono/plan a una alumna desde WhatsApp.
    Parámetros:
    - nombre_o_tel_alumna: Nombre, apellido o teléfono de la alumna (ej: 'Laila Marzzuck', 'Marcela').
    - nombre_o_clases_plan: Cantidad de clases o nombre del plan (ej: '8', 'Plan 8 clases', '4', '12').
      Si se deja vacío, renueva automáticamente el mismo plan que la alumna ya venía teniendo.
    """
    try:
        from plugins.membresias.backend.models import Plan, Suscripcion
    except ImportError:
        return "El módulo de membresías no está disponible en este momento."

    alumna, matches, err = buscar_alumna_flexible(nombre_o_tel_alumna)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(nombre_o_tel_alumna, matches, "renovarle el abono")
    elif not alumna:
        return f"✦ No encontré a ninguna alumna registrada como '{nombre_o_tel_alumna}' en Violett Pilates. Verificá cómo figura su nombre o pasame su número de teléfono."

    # Identificar cantidad de clases si vino pegada en el parámetro
    if not nombre_o_clases_plan:
        m_num = re.search(r'\b(1|4|8|12|16)\s*clases?\b', nombre_o_tel_alumna, re.IGNORECASE)
        if not m_num:
            m_num = re.search(r'\b(1|4|8|12|16)\b', nombre_o_tel_alumna)
        if m_num:
            nombre_o_clases_plan = m_num.group(1)

    # Identificar el Plan a asignar
    plan_seleccionado = None
    if nombre_o_clases_plan:
        txt_plan = str(nombre_o_clases_plan).strip().lower()
        num_match = re.search(r'\b(1|4|8|12|16)\b', txt_plan)
        if num_match:
            cant_clases = int(num_match.group(1))
            plan_seleccionado = Plan.objects.filter(is_active=True, cantidad_clases=cant_clases).first()
        if not plan_seleccionado:
            plan_seleccionado = Plan.objects.filter(is_active=True, nombre__icontains=txt_plan).first()

    # Si no se especificó o no se encontró, tomar el último plan que tuvo la alumna
    if not plan_seleccionado:
        ultima_sub = Suscripcion.objects.filter(usuario=alumna).select_related('plan').order_by('-fecha_inicio').first()
        if ultima_sub and ultima_sub.plan and ultima_sub.plan.is_active:
            plan_seleccionado = ultima_sub.plan
        else:
            plan_seleccionado = Plan.objects.filter(is_active=True, cantidad_clases=8).first() or Plan.objects.filter(is_active=True).first()

    if not plan_seleccionado:
        return "No hay planes activos configurados en el sistema para poder asignar."

    hoy = timezone.localdate()
    vencimiento = hoy + datetime.timedelta(days=30)

    # 1. Vencer suscripciones activas anteriores
    Suscripcion.objects.filter(usuario=alumna, estado__in=['ACTIVO', 'AGOTADO']).update(estado='VENCIDO')

    # 2. Crear nueva suscripción activa
    nueva_sub = Suscripcion.objects.create(
        usuario=alumna,
        plan=plan_seleccionado,
        clases_restantes=plan_seleccionado.cantidad_clases,
        fecha_inicio=hoy,
        fecha_vencimiento=vencimiento,
        estado='ACTIVO'
    )

    # 3. Disparar hooks de eventos
    try:
        from backend_core.hooks import registry
        registry.execute('plan_asignado', data={'suscripcion': nueva_sub, 'usuario': alumna, 'plan': plan_seleccionado})
    except Exception as e:
        logger.warning(f"Error ejecutando hook 'plan_asignado': {e}")

    # 4. Auto-agendar en turnos recurrentes fijos si la alumna tiene esquema configurado y no fue procesado
    try:
        from plugins.recurrencias.backend.services import auto_agendar_recurrencias_usuario
        auto_agendar_recurrencias_usuario(alumna, nueva_sub)
    except Exception as e:
        logger.warning(f"Error auto-agendando recurrencias: {e}")

    nueva_sub.refresh_from_db()
    from plugins.membresias.backend.models import ReservaMembresia
    reservas_agendadas = ReservaMembresia.objects.filter(suscripcion=nueva_sub).count()

    nombre_completo = f"{alumna.nombre} {alumna.apellido}".strip() or alumna.email.split('@')[0]
    precio_str = f"${plan_seleccionado.precio:,.0f}".replace(",", ".") if hasattr(plan_seleccionado, 'precio') and plan_seleccionado.precio else "Consultar"

    detalle_fijo = f"{reservas_agendadas} turnos fijos del mes" if reservas_agendadas > 0 else "0 (no tiene horarios fijos configurados)"
    detalle_libres = f"{nueva_sub.clases_restantes}"
    if nueva_sub.clases_restantes == 0 and reservas_agendadas > 0:
        detalle_libres += f" (los {plan_seleccionado.cantidad_clases} créditos se asignaron a sus turnos fijos)"

    return f"""✦ ¡Listo Deby! Le renové el plan a {nombre_completo}:
• Plan acreditado: {plan_seleccionado.nombre} ({precio_str})
• Créditos cargados: {plan_seleccionado.cantidad_clases} clases
• Clases fijas agendadas automáticamente: {detalle_fijo}
• Créditos libres restantes: {detalle_libres}
• Vigencia: Hasta el {vencimiento.strftime('%d/%m/%Y')} (30 días)

El abono ya quedó registrado y activo en el sistema 🌸."""


@tool
def consultar_alumna_detalle(nombre_o_tel: str) -> str:
    """
    Comando para la dueña: busca a una alumna y muestra su estado completo:
    plan actual, clases disponibles, vencimiento, teléfono, últimas clases a las que asistió y próximas agendadas.
    NUNCA inventa datos: si no existe, avisa que no fue encontrada.
    """
    alumna, matches, err = buscar_alumna_flexible(nombre_o_tel)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(nombre_o_tel, matches, "ver su ficha y abono")
    elif not alumna:
        return f"✦ No encontré a ninguna alumna registrada con '{nombre_o_tel}' en la base de datos."

    registrar_alumna_activa(alumna)

    from core.services import actualizar_reservas_pasadas_a_tomadas
    actualizar_reservas_pasadas_a_tomadas(usuario=alumna)

    nombre_completo = f"{alumna.nombre} {alumna.apellido}".strip()
    tel = alumna.telefono or "No registrado"
    email = alumna.email

    from plugins.membresias.backend.models import Suscripcion
    sub = Suscripcion.objects.filter(usuario=alumna, estado__in=['ACTIVO', 'AGOTADO']).select_related('plan').first()
    
    if sub:
        try:
            from plugins.membresias.backend.services import calcular_metricas_suscripcion
            metricas = calcular_metricas_suscripcion(sub, usuario=alumna)
            sub.refresh_from_db()
            info_plan = f"• Plan actual: {sub.plan.nombre}\n• Créditos disponibles: {metricas['clases_restantes']}\n• Clases agendadas por tomar: {metricas['clases_pendientes']}\n• Clases tomadas: {metricas['clases_tomadas']}\n• Vence: {sub.fecha_vencimiento.strftime('%d/%m/%Y')}\n• Estado: {sub.estado}"
        except Exception:
            info_plan = f"• Plan actual: {sub.plan.nombre}\n• Créditos restantes: {sub.clases_restantes}\n• Vence: {sub.fecha_vencimiento.strftime('%d/%m/%Y')}\n• Estado: {sub.estado}"
    else:
        info_plan = "• Plan actual: Sin plan activo actualmente."

    dias_es = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']

    # Clases asistidas recientes
    asistidas = Reserva.objects.filter(
        usuario=alumna,
        estado='TOMADA'
    ).select_related('turno', 'turno__clase').order_by('-turno__fecha', '-turno__hora_inicio')[:4]

    if asistidas.exists():
        lista_asistidas = []
        for r in asistidas:
            t = r.turno
            dia_str = dias_es[t.fecha.weekday()]
            prof_obj = obtener_profesor_de_turno(t)
            profe = f" (Profe: {prof_obj.nombre})" if prof_obj and hasattr(prof_obj, 'nombre') else ""
            lista_asistidas.append(f"  • {dia_str} {t.fecha.strftime('%d/%m')} a las {t.hora_inicio.strftime('%H:%M')} hs ({t.clase.nombre}{profe})")
        info_asistidas = "Últimas clases a las que asistió:\n" + "\n".join(lista_asistidas)
    else:
        info_asistidas = "Clases asistidas: No registra asistencias recientes."

    today = timezone.localdate()
    futuras = Reserva.objects.filter(
        usuario=alumna,
        turno__fecha__gte=today,
        estado='CONFIRMADA'
    ).select_related('turno', 'turno__clase').order_by('turno__fecha', 'turno__hora_inicio')[:5]

    if futuras.exists():
        lista_turnos = []
        for r in futuras:
            t = r.turno
            dia_str = dias_es[t.fecha.weekday()]
            prof_obj = obtener_profesor_de_turno(t)
            profe = f" (Profe: {prof_obj.nombre})" if prof_obj and hasattr(prof_obj, 'nombre') else ""
            lista_turnos.append(f"  • {dia_str} {t.fecha.strftime('%d/%m')} a las {t.hora_inicio.strftime('%H:%M')} hs{profe}")
        info_turnos = "Próximas clases agendadas:\n" + "\n".join(lista_turnos)
    else:
        info_turnos = "Próximas clases: No tiene turnos reservados próximamente."

    return f"""✦ Ficha de Alumna: {nombre_completo}
• Teléfono: {tel}
• Email: {email}
{info_plan}

{info_asistidas}

{info_turnos}"""


@tool
def consultar_asistencias_alumna_duena(nombre_o_tel_alumna: str, filtro: str = "") -> str:
    """
    Comando para la dueña (Deby): Consulta el historial de clases a las que asistió una alumna,
    mostrando fecha, día, hora, profesor/a a cargo, número de clase dentro de su abono (ej: Clase 1 de 8)
    y el plan correspondiente (Plan Actual vs Plan Anterior).
    También resume asistencias, clases agendadas por tomar, canceladas y créditos libres.
    
    Parámetros:
      - nombre_o_tel_alumna: Nombre o teléfono de la alumna (ej: 'Luz Dobias', 'Luz', '1167437391').
      - filtro: Opcional. 'actual' para solo el plan vigente, o el nombre de un mes (ej: 'noviembre', 'octubre').
    """
    alumna, matches, err = buscar_alumna_flexible(nombre_o_tel_alumna)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(nombre_o_tel_alumna, matches, "ver su historial de asistencias")
    elif not alumna:
        return f"✦ No encontré a ninguna alumna registrada con '{nombre_o_tel_alumna}' en la base de datos."

    registrar_alumna_activa(alumna)

    from core.services import actualizar_reservas_pasadas_a_tomadas
    actualizar_reservas_pasadas_a_tomadas(usuario=alumna)

    from plugins.membresias.backend.models import Suscripcion, ReservaMembresia
    subs = list(Suscripcion.objects.filter(usuario=alumna).select_related('plan').order_by('fecha_inicio'))
    sub_actual = Suscripcion.objects.filter(usuario=alumna, estado__in=['ACTIVO', 'AGOTADO']).order_by('-fecha_inicio').first()

    todas_reservas = list(Reserva.objects.filter(usuario=alumna).select_related('turno__clase').order_by('turno__fecha', 'turno__hora_inicio'))

    # Mapeo de reservas a suscripciones para numerar clases cronológicamente
    reserva_sub_map = {}
    for r in todas_reservas:
        rm = ReservaMembresia.objects.filter(reserva=r).select_related('suscripcion__plan').first()
        if rm:
            reserva_sub_map[r.id] = rm.suscripcion
        else:
            sub_matched = None
            for s in reversed(subs):
                if s.fecha_inicio <= r.turno.fecha <= s.fecha_vencimiento:
                    sub_matched = s
                    break
            if not sub_matched and subs:
                for s in reversed(subs):
                    if s.fecha_inicio <= r.turno.fecha:
                        sub_matched = s
                        break
                if not sub_matched:
                    sub_matched = subs[0]
            reserva_sub_map[r.id] = sub_matched

    plan_counters = {}
    reserva_info = {}
    for r in todas_reservas:
        sub = reserva_sub_map.get(r.id)
        if sub:
            sub_id_str = str(sub.id)
            current_cnt = plan_counters.get(sub_id_str, 0)
            num_clase = None
            if r.estado in ['TOMADA', 'AUSENTE', 'CONFIRMADA']:
                current_cnt += 1
                plan_counters[sub_id_str] = current_cnt
                num_clase = current_cnt
            es_actual = bool(sub_actual and sub.id == sub_actual.id)
            reserva_info[r.id] = {
                'sub': sub,
                'numero_clase': num_clase,
                'total_clases_plan': sub.plan.cantidad_clases,
                'es_plan_actual': es_actual,
            }
        else:
            reserva_info[r.id] = {
                'sub': None,
                'numero_clase': None,
                'total_clases_plan': None,
                'es_plan_actual': False,
            }

    meses_map = {
        'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4, 'mayo': 5, 'junio': 6,
        'julio': 7, 'agosto': 8, 'septiembre': 9, 'setiembre': 9, 'octubre': 10, 'noviembre': 11, 'diciembre': 12
    }
    filtro_lower = (filtro or "").lower().strip()
    mes_filtro = None
    for mes_nombre, mes_num in meses_map.items():
        if mes_nombre in filtro_lower:
            mes_filtro = mes_num
            break

    solo_actual = 'actual' in filtro_lower or 'activo' in filtro_lower or 'este plan' in filtro_lower

    reservas_consideradas = todas_reservas
    if mes_filtro:
        reservas_consideradas = [r for r in reservas_consideradas if r.turno.fecha.month == mes_filtro]
    elif solo_actual and sub_actual:
        reservas_consideradas = [r for r in reservas_consideradas if reserva_info[r.id]['sub'] and reserva_info[r.id]['sub'].id == sub_actual.id]

    dias_es = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
    
    asistidas = [r for r in reservas_consideradas if r.estado == 'TOMADA']
    now = timezone.localtime()
    today = now.date()
    now_time = now.time()
    pendientes = [
        r for r in reservas_consideradas 
        if r.estado == 'CONFIRMADA' and (r.turno.fecha > today or (r.turno.fecha == today and r.turno.hora_inicio >= now_time))
    ]
    canceladas = [r for r in reservas_consideradas if r.estado.startswith('CANCELADA')]

    nombre_completo = f"{alumna.nombre} {alumna.apellido}".strip()
    
    if sub_actual:
        resumen_plan = f"• Plan actual: {sub_actual.plan.nombre} ({sub_actual.clases_restantes} créditos libres • Vence: {sub_actual.fecha_vencimiento.strftime('%d/%m/%Y')})"
    else:
        resumen_plan = "• Plan actual: Sin membresía activa actualmente."

    lineas_salida = [
        f"✦ Asistencias y Clases: {nombre_completo}",
        resumen_plan,
        f"• Balance: {len(asistidas)} asistida(s) | {len(pendientes)} pendiente(s) por tomar | {len(canceladas)} cancelada(s)"
    ]

    if asistidas:
        lineas_salida.append("\nClases a las que asistió:")
        for r in asistidas:
            info = reserva_info[r.id]
            dia_str = dias_es[r.turno.fecha.weekday()]
            p = obtener_profesor_de_turno(r.turno)
            profe_str = f" - Profe: {p.nombre}" if p and hasattr(p, 'nombre') else ""
            num_str = f"Clase {info['numero_clase']} de {info['total_clases_plan']}" if info['numero_clase'] else "Clase puntual"
            sub = info['sub']
            if info['es_plan_actual']:
                plan_tag = " [✦ Plan Actual]"
            elif sub:
                plan_tag = f" [Plan Anterior ({sub.fecha_inicio.strftime('%d/%m')} al {sub.fecha_vencimiento.strftime('%d/%m')})]"
            else:
                plan_tag = ""
            lineas_salida.append(f"  • {num_str}: {dia_str} {r.turno.fecha.strftime('%d/%m')} a las {r.turno.hora_inicio.strftime('%H:%M')} hs ({r.turno.clase.nombre}{profe_str}){plan_tag}")
    else:
        lineas_salida.append("\n• No registra clases asistidas (tomadas) en este período.")

    if pendientes:
        lineas_salida.append("\nPróximas clases agendadas por tomar:")
        for r in pendientes:
            info = reserva_info[r.id]
            dia_str = dias_es[r.turno.fecha.weekday()]
            p = obtener_profesor_de_turno(r.turno)
            profe_str = f" - Profe: {p.nombre}" if p and hasattr(p, 'nombre') else ""
            num_str = f"Clase {info['numero_clase']} de {info['total_clases_plan']}" if info['numero_clase'] else "Clase puntual"
            lineas_salida.append(f"  • {num_str}: {dia_str} {r.turno.fecha.strftime('%d/%m')} a las {r.turno.hora_inicio.strftime('%H:%M')} hs ({r.turno.clase.nombre}{profe_str})")

    if canceladas:
        lineas_salida.append("\nClases canceladas:")
        for r in canceladas:
            dia_str = dias_es[r.turno.fecha.weekday()]
            lineas_salida.append(f"  • Cancelada: {dia_str} {r.turno.fecha.strftime('%d/%m')} {r.turno.hora_inicio.strftime('%H:%M')} hs (Crédito reintegrado)")

    return "\n".join(lineas_salida)


@tool
def agendar_alumna_en_turno_duena(nombre_o_tel_alumna: str, fecha_o_dia: str, hora_str: str, forzar: bool = False, es_manual: bool = False) -> str:
    """
    Comando para la dueña: inscribe a una alumna en una camilla de un turno específico.
    Soporta tanto alumnas registradas con app como gente que no tiene app (alumnas manuales o invitadas).
    Si la persona no tiene cuenta en la app o Deby pide anotarla de forma manual / sin app, aparta la camilla directamente con su nombre.
    Si la alumna está registrada en el sistema pero no tiene créditos disponibles, le avisa a Deby explicándole el motivo exacto.
    
    Parámetros:
    - nombre_o_tel_alumna: Nombre o teléfono de la alumna (ej: 'Luz Dobias', 'Alejandra Rivarola', 'Paula manual', 'Marcela (sin app)').
    - fecha_o_dia: 'hoy', 'mañana' o nombre del día / fecha (ej: 'lunes', 'viernes', '20/11/2026').
    - hora_str: Hora de inicio (ej: '15:30', '15;30', '18:00', '19', '20').
    - forzar: True únicamente si Deby explícitamente confirmó que la anote de todas formas aunque no tenga créditos libres o como cortesía.
    - es_manual: True si se debe anotar como alumna manual sin app directamente.
    """
    target_date = resolver_fecha(fecha_o_dia)
    hora_clean = normalizar_hora_str(hora_str, fecha_o_dia)

    # Detectar si el texto pide explícitamente inscripción manual o sin app
    patron_manual = r'[\(\[\{]?(?:que\s+|q\s+)?(?:manual|manuales|sin\s+app|no\s+tiene\s+app|sin\s+cuenta|de\s+prueba|invitada|externa|alumna\s+manual)[\)\]\}]?'
    if re.search(patron_manual, nombre_o_tel_alumna, re.IGNORECASE):
        es_manual = True

    # Extraer teléfono si viene incluido (ej: "Marcela tel: 1162051543")
    tel_extraido = ""
    m_tel = re.search(r'(?:tel(?:[eé]fono)?|cel(?:ular)?|wpp)?[:\s]*(\+?\d{8,14})\b', nombre_o_tel_alumna, re.IGNORECASE)
    if m_tel:
        tel_extraido = m_tel.group(1).strip()

    # Limpiar nombre de etiquetas
    nom_limpio = re.sub(patron_manual, '', nombre_o_tel_alumna, flags=re.IGNORECASE)
    if tel_extraido:
        nom_limpio = nom_limpio.replace(tel_extraido, '')
    nom_limpio = re.sub(r'\b(?:tel(?:[eé]fono)?|cel(?:ular)?|wpp)[:\s]*', '', nom_limpio, flags=re.IGNORECASE)
    nom_limpio = re.sub(r'[\(\[\{\)\]\}]', '', nom_limpio).strip()
    if not nom_limpio:
        nom_limpio = nombre_o_tel_alumna.strip()

    alumna = None
    matches = []
    err = None

    if not es_manual:
        alumna, matches, err = buscar_alumna_flexible(nom_limpio)
        if err == "multiples":
            return formatear_opciones_human_in_the_loop(
                nom_limpio, 
                matches, 
                f"anotarla para el {target_date.strftime('%d/%m/%Y')} a las {hora_clean} hs"
            )

    turnos = Turno.objects.filter(
        fecha=target_date,
        hora_inicio__startswith=hora_clean,
        estado='PROGRAMADO'
    ).select_related('clase')

    if not turnos.exists():
        h_dt = resolver_hora(hora_clean)
        turnos = Turno.objects.filter(
            fecha=target_date,
            hora_inicio__hour=h_dt.hour,
            hora_inicio__minute=h_dt.minute,
            estado='PROGRAMADO'
        ).select_related('clase')

    if not turnos.exists():
        # Si la hora exacta no existe, buscar los turnos disponibles de ese día para sugerirlos
        turnos_dia = Turno.objects.filter(fecha=target_date, estado='PROGRAMADO', cupo_actual__gt=0).select_related('clase').order_by('hora_inicio')
        if turnos_dia.exists():
            lista_horarios = []
            for t_item in turnos_dia:
                p_item = obtener_profesor_de_turno(t_item)
                p_str = f" (Profe: {p_item.nombre})" if p_item and hasattr(p_item, 'nombre') else ""
                lista_horarios.append(f"• {t_item.hora_inicio.strftime('%H:%M')} hs: {t_item.cupo_actual} camilla(s) libre(s){p_str}")
            return f"✦ No encontré una clase programada exactamente a las {hora_clean} hs para el {target_date.strftime('%d/%m/%Y')}.\n\nLos horarios con camillas disponibles para ese día son:\n" + "\n".join(lista_horarios) + f"\n\n¿En cuál de estos querés que anote a {nom_limpio}?"
        else:
            return f"✦ No encontré ninguna clase programada para el {target_date.strftime('%d/%m/%Y')} a las {hora_clean} hs, y para esa fecha todas las camillas están completas o no hay grilla."

    turno = turnos.first()
    dias_es = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
    dia_nom = dias_es[target_date.weekday()]
    prof_obj = obtener_profesor_de_turno(turno)
    profe_str = f" con la profe {prof_obj.nombre}" if prof_obj and hasattr(prof_obj, 'nombre') else ""

    # Si se solicitó explícitamente manual o la alumna no está registrada en el sistema
    if es_manual or not alumna:
        if turno.cupo_actual <= 0:
            return f"La clase del {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs ya tiene todas sus camillas ocupadas."
        reserva = Reserva.objects.create(
            turno=turno,
            usuario=None,
            nombre_temporal=nom_limpio,
            telefono_temporal=tel_extraido,
            tipo_reserva='MANUAL_TEMPORAL',
            es_recurrente=False,
            estado='CONFIRMADA'
        )
        turno.cupo_actual = max(0, turno.cupo_actual - 1)
        turno.save(update_fields=['cupo_actual'])
        from backend_core.hooks import registry
        try:
            registry.execute('reserva_creada', reserva)
        except Exception as ex_h:
            logger.warning(f"Error hook reserva_creada en agendar_alumna_en_turno_duena: {ex_h}")
        return f"✦ ¡Listo Deby! Anoté a {nom_limpio} para el {dia_nom} {target_date.strftime('%d/%m/%Y')} a las {turno.hora_inicio.strftime('%H:%M')} hs{profe_str} (alumna manual / sin app). Quedan {turno.cupo_actual} camilla(s) libre(s) en ese bloque."

    # Verificar si ya está anotada como alumna registrada
    if Reserva.objects.filter(turno=turno, usuario=alumna, estado='CONFIRMADA').exists():
        return f"{alumna.nombre} ya tiene una camilla reservada en ese horario ({dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs)."

    if turno.cupo_actual <= 0:
        return f"La clase del {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs ya tiene todas sus camillas ocupadas."

    # Verificar situación de créditos antes de agendar
    from core.services import analizar_creditos_y_motivo_alumna, registrar_log_movimiento
    tiene_creditos, creditos_libres, motivo_creditos, futuras_list, sub = analizar_creditos_y_motivo_alumna(alumna, target_date=target_date)

    dias_es = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
    dia_nom = dias_es[target_date.weekday()]

    if not tiene_creditos and not forzar:
        opciones = []
        if futuras_list:
            prox = futuras_list[0]
            opciones.append(f"1. **Moverle una clase ya agendada:** Puedo cambiarle su clase del {prox['fecha_str']} a las {prox['hora_str']} hs por este horario nuevo.")
        opciones.append(f"2. **Renovarle el abono:** Asignarle o renovarle su plan mensual.")
        opciones.append(f"3. **Inscribirla igual:** Si querés anotarla de cortesía o ajuste manual, decime *'anotale igual'* y la inscribo en la camilla.")

        return (
            f"✦ **Deby, {alumna.nombre} {alumna.apellido} no tiene créditos disponibles para la clase del {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs.**\n\n"
            f"📋 **Situación de su abono:**\n{motivo_creditos}\n\n"
            f"💡 **¿Cómo querés resolverlo?**\n" + "\n".join(opciones)
        )

    from plugins.membresias.backend.models import Suscripcion, ReservaMembresia

    reserva = Reserva.objects.create(
        turno=turno,
        usuario=alumna,
        estado='CONFIRMADA'
    )
    turno.cupo_actual = max(0, turno.cupo_actual - 1)
    turno.save()

    if sub:
        ReservaMembresia.objects.create(reserva=reserva, suscripcion=sub)
        if sub.clases_restantes > 0:
            sub.clases_restantes -= 1
            if sub.clases_restantes == 0:
                sub.estado = 'AGOTADO'
            sub.save()

    # Log de auditoría
    motivo_log = 'Inscripción autorizada por Débora sin créditos disponibles' if not tiene_creditos else 'Inscripción por WhatsApp'
    registrar_log_movimiento(
        usuario=alumna,
        turno=turno,
        tipo_movimiento='RESERVA_CREADA',
        reserva=reserva,
        estado_anterior='',
        estado_nuevo='CONFIRMADA',
        realizado_por='Débora (WhatsApp)',
        motivo=motivo_log
    )

    from backend_core.hooks import registry
    try:
        registry.execute('reserva_creada', reserva)
    except Exception as ex_h:
        logger.warning(f"Error hook reserva_creada en agendar_alumna_en_turno_duena: {ex_h}")

    nombre_completo = f"{alumna.nombre} {alumna.apellido}".strip()
    prof_obj = obtener_profesor_de_turno(turno)
    profe_str = f" con la profe {prof_obj.nombre}" if prof_obj and hasattr(prof_obj, 'nombre') else ""
    
    nota_forzar = " (autorizada por vos sin créditos libres en su plan)" if not tiene_creditos else ""
    return f"✦ ¡Listo Deby! Anoté a {nombre_completo} para el {target_date.strftime('%d/%m/%Y')} a las {turno.hora_inicio.strftime('%H:%M')} hs{profe_str}{nota_forzar}. Quedan {turno.cupo_actual} camilla(s) libre(s) en ese bloque."


@tool
def cancelar_reserva_alumna_duena(nombre_o_tel_alumna: str, fecha_o_dia: str = "hoy", hora_str: str = "") -> str:
    """
    Comando para la dueña: cancela la reserva de una alumna en una clase puntual y libera la camilla (sacar alumna de la clase).
    """
    target_date = resolver_fecha(fecha_o_dia)
    alumna, matches, err = buscar_alumna_flexible(nombre_o_tel_alumna)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(
            nombre_o_tel_alumna,
            matches,
            f"darla de baja de la clase del {target_date.strftime('%d/%m/%Y')}" + (f" a las {hora_str}" if hora_str else "")
        )

    qs = Reserva.objects.filter(turno__fecha=target_date, estado='CONFIRMADA').select_related('turno', 'usuario')

    if alumna:
        qs = qs.filter(usuario=alumna)
    else:
        # Si no existe como usuario, buscar por nombre temporal (alumna manual)
        qs = qs.filter(nombre_temporal__icontains=nombre_o_tel_alumna.strip())

    if hora_str:
        h = hora_str.lower().replace('hs', '').replace('h', '').strip()
        qs = qs.filter(turno__hora_inicio__startswith=h)

    if not qs.exists():
        nom_ref = alumna.nombre if alumna else nombre_o_tel_alumna
        return f"✦ No encontré ninguna reserva activa de {nom_ref} para el {target_date.strftime('%d/%m/%Y')}."

    reserva = qs.first()
    turno = reserva.turno
    reserva.estado = 'CANCELADA_TIEMPO'
    reserva.save()

    max_c = turno.clase.cupo_maximo if turno.clase else 3
    turno.cupo_actual = min(max_c, turno.cupo_actual + 1)
    turno.save()

    # Reintegrar crédito si es alumna registrada
    if reserva.usuario:
        from plugins.membresias.backend.models import Suscripcion, ReservaMembresia
        ReservaMembresia.objects.filter(reserva=reserva).delete()
        sub = Suscripcion.objects.filter(usuario=reserva.usuario, estado__in=['ACTIVO', 'AGOTADO']).first()
        if sub:
            sub.clases_restantes += 1
            sub.estado = 'ACTIVO'
            sub.save()

    from backend_core.hooks import registry
    try:
        registry.execute('reserva_cancelada_a_tiempo', reserva)
    except Exception:
        pass

    nombre_display = f"{reserva.usuario.nombre} {reserva.usuario.apellido}".strip() if reserva.usuario else (reserva.nombre_temporal or nombre_o_tel_alumna)
    return f"✦ ¡Listo Deby! Saqué a {nombre_display} de la clase del {target_date.strftime('%d/%m/%Y')} a las {turno.hora_inicio.strftime('%H:%M')} hs. Se liberó la camilla (ahora hay {turno.cupo_actual} libres) y se le reintegró el crédito en su abono."


@tool
def consultar_agenda_completa_dia(fecha_o_dia: str = "hoy", hora_str: str = "") -> str:
    """
    Comando para la dueña: muestra la grilla completa de clases del día con los nombres de las alumnas
    anotadas en cada camilla, profesoras a cargo y camillas vacías.
    Si se especifica 'hora_str' (ej: '18:00', '18hs', '15:30', '15'), detalla puntualmente quiénes asisten a esa clase.
    """
    target_date = resolver_fecha(fecha_o_dia)
    dias_es = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
    dia_nom = dias_es[target_date.weekday()]

    turnos = Turno.objects.filter(
        fecha=target_date,
        estado='PROGRAMADO'
    ).prefetch_related('reservas__usuario').order_by('hora_inicio')

    if hora_str:
        h_clean = hora_str.lower().replace('hs', '').replace('h', '').strip()
        turnos = turnos.filter(hora_inicio__startswith=h_clean)

    if not turnos.exists():
        if hora_str:
            return f"✦ Deby, no encontré una clase programada a las {hora_str} para el {dia_nom} {target_date.strftime('%d/%m/%Y')}."
        return f"No hay turnos programados en la agenda para el {dia_nom} {target_date.strftime('%d/%m/%Y')}."

    if hora_str and turnos.count() == 1:
        t = turnos.first()
        prof_obj = obtener_profesor_de_turno(t)
        profe = f" | Profe: {prof_obj.nombre}" if prof_obj and hasattr(prof_obj, 'nombre') else ""
        reservas = [r for r in t.reservas.all() if r.estado in ['CONFIRMADA', 'TOMADA']]
        cant = len(reservas)
        nombres = []
        for r in reservas:
            nom = f"{r.usuario.nombre} {r.usuario.apellido}".strip() if r.usuario else (r.nombre_temporal or "Alumna puntual")
            if r.estado == 'TOMADA':
                nom += " (Asistió)"
            nombres.append(nom)
        nombres_str = ", ".join(nombres) if nombres else "Ninguna (todas las camillas libres)"
        libres = 3 - cant
        return f"✦ Clase de las {t.hora_inicio.strftime('%H:%M')} hs ({dia_nom} {target_date.strftime('%d/%m/%Y')}):\n• Alumnas inscriptas ({cant}/3): {nombres_str}\n• Camillas libres: {libres}\n• Profesora a cargo:{profe or ' Sin asignar'}"

    lineas = [f"✦ Agenda de Violett Pilates - {dia_nom} {target_date.strftime('%d/%m/%Y')}:"]
    for t in turnos:
        prof_obj = obtener_profesor_de_turno(t)
        profe = f" | Profe: {prof_obj.nombre}" if prof_obj and hasattr(prof_obj, 'nombre') else ""
        reservas = [r for r in t.reservas.all() if r.estado in ['CONFIRMADA', 'TOMADA']]
        cant = len(reservas)
        nombres = []
        for r in reservas:
            nom = f"{r.usuario.nombre} {r.usuario.apellido}".strip() if r.usuario else (r.nombre_temporal or "Alumna puntual")
            if r.estado == 'TOMADA':
                nom += " (Asistió)"
            nombres.append(nom)
        nombres_str = ", ".join(nombres) if nombres else "Sin alumnas aún"
        libres = 3 - cant
        lineas.append(f"• {t.hora_inicio.strftime('%H:%M')} hs ({cant}/3 ocupadas){profe}\n  Alumnas: {nombres_str} ({libres} camilla(s) libre(s))")

    return "\n\n".join(lineas)


@tool
def crear_clase_y_agendar_alumna_duena(fecha_o_dia: str, hora_str: str, nombre_o_tel_alumna: str = "", forzar: bool = False, es_manual: bool = False) -> str:
    """
    Comando exclusivo de la dueña (Deby) para ABRIR o CREAR una clase/turno nuevo fuera de la grilla habitual
    en una fecha y horario puntual, y opcionalmente dejar anotada a una alumna en el mismo paso (registrada o manual sin app).
    Parámetros:
    - fecha_o_dia: Día de la semana o fecha (ej: 'sábado', 'mañana', 'hoy', '07/11/2026').
    - hora_str: Hora de inicio de la clase (ej: '17:00', '17hs', '17', '15;30').
    - nombre_o_tel_alumna: Nombre o teléfono de la alumna a inscribir (ej: 'Alex Agüero', 'Martina', 'Camila manual'). Opcional.
    - es_manual: True si se anota como alumna manual sin app.
    """
    target_date = resolver_fecha(fecha_o_dia)
    hora_clean = normalizar_hora_str(hora_str, fecha_o_dia)

    patron_manual = r'[\(\[\{]?(?:que\s+|q\s+)?(?:manual|manuales|sin\s+app|no\s+tiene\s+app|sin\s+cuenta|de\s+prueba|invitada|externa|alumna\s+manual)[\)\]\}]?'
    if re.search(patron_manual, nombre_o_tel_alumna, re.IGNORECASE):
        es_manual = True

    tel_extraido = ""
    m_tel = re.search(r'(?:tel(?:[eé]fono)?|cel(?:ular)?|wpp)?[:\s]*(\+?\d{8,14})\b', nombre_o_tel_alumna, re.IGNORECASE)
    if m_tel:
        tel_extraido = m_tel.group(1).strip()

    nom_limpio = re.sub(patron_manual, '', nombre_o_tel_alumna, flags=re.IGNORECASE)
    if tel_extraido:
        nom_limpio = nom_limpio.replace(tel_extraido, '')
    nom_limpio = re.sub(r'\b(?:tel(?:[eé]fono)?|cel(?:ular)?|wpp)[:\s]*', '', nom_limpio, flags=re.IGNORECASE)
    nom_limpio = re.sub(r'[\(\[\{\)\]\}]', '', nom_limpio).strip()

    clase_obj = Clase.objects.filter(is_active=True).first()
    if not clase_obj:
        return "No hay una disciplina activa en el sistema para asociar la nueva clase."

    h, m = map(int, hora_clean.split(':'))
    h_fin = (h + 1) % 24

    turno = Turno.objects.filter(
        fecha=target_date,
        hora_inicio__startswith=hora_clean,
        estado='PROGRAMADO'
    ).first()

    es_nueva = False
    if not turno:
        turno = Turno.objects.create(
            clase=clase_obj,
            fecha=target_date,
            hora_inicio=datetime.time(h, m),
            hora_fin=datetime.time(h_fin, m),
            cupo_actual=clase_obj.cupo_maximo,
            estado='PROGRAMADO'
        )
        es_nueva = True

    dias_es = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
    dia_nom = dias_es[target_date.weekday()]

    if not nom_limpio:
        accion_str = "Creé la nueva clase" if es_nueva else "Ya existía la clase"
        return f"✦ ¡Listo Deby! {accion_str} de {clase_obj.nombre} para el {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs ({turno.cupo_actual} camillas disponibles)."

    alumna = None
    if not es_manual:
        alumna, matches, err = buscar_alumna_flexible(nom_limpio)
        if err == "multiples":
            return formatear_opciones_human_in_the_loop(
                nom_limpio,
                matches,
                f"anotarla para la clase del {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs"
            )

    # Validar si ya está anotada
    if alumna:
        ya_anotada = Reserva.objects.filter(
            turno=turno,
            usuario=alumna,
            estado__in=['CONFIRMADA', 'TOMADA']
        ).exists()
        if ya_anotada:
            return f"✦ Deby, {alumna.nombre} {alumna.apellido} ya está inscripta en la clase del {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs."

        if turno.cupo_actual <= 0:
            return f"✦ La clase del {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs ya tiene todas sus camillas ocupadas."

        from core.services import analizar_creditos_y_motivo_alumna, registrar_log_movimiento
        tiene_creditos, creditos_libres, motivo_creditos, futuras_list, sub = analizar_creditos_y_motivo_alumna(alumna, target_date=target_date)

        if not tiene_creditos and not forzar:
            accion_str = "Creé la nueva clase" if es_nueva else "Ya existía la clase"
            return (
                f"✦ **Deby, {accion_str} de {clase_obj.nombre} para el {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs ({turno.cupo_actual} camillas disponibles), pero NO anoté a {alumna.nombre} {alumna.apellido} porque no tiene créditos libres en su plan.**\n\n"
                f"📋 **Situación de su abono:**\n{motivo_creditos}\n\n"
                f"💡 ¿Querés que le renueve el abono, le cambie una clase agendada o la anoto de todas formas?"
            )

        res_creada = Reserva.objects.create(
            turno=turno,
            usuario=alumna,
            estado='CONFIRMADA'
        )
        turno.cupo_actual = max(0, turno.cupo_actual - 1)
        turno.save()
        from backend_core.hooks import registry
        try:
            registry.execute('reserva_creada', res_creada)
        except Exception as ex_h:
            logger.warning(f"Error hook reserva_creada: {ex_h}")

        # Descontar crédito de suscripción activa si tiene
        creditos_msg = ""
        try:
            from plugins.membresias.backend.models import Suscripcion
            sub = Suscripcion.objects.filter(usuario=alumna, estado='ACTIVO').order_by('-fecha_inicio').first()
            if sub and sub.clases_restantes > 0:
                sub.clases_restantes = max(0, sub.clases_restantes - 1)
                if sub.clases_restantes == 0:
                    sub.estado = 'AGOTADO'
                sub.save()
                creditos_msg = f" (Le quedan {sub.clases_restantes} clases en su {sub.plan.nombre})"
        except Exception:
            pass

        accion_str = "Creé la nueva clase" if es_nueva else "En la clase"
        return f"✦ ¡Listo Deby! {accion_str} de {clase_obj.nombre} para el {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs y ya dejé anotado/a a {alumna.nombre} {alumna.apellido}{creditos_msg}. Quedan {turno.cupo_actual} camillas libres."
    else:
        # Reserva puntual manual sin cuenta
        if turno.cupo_actual <= 0:
            return f"✦ La clase del {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs ya tiene todas sus camillas ocupadas."

        res_manual = Reserva.objects.create(
            turno=turno,
            usuario=None,
            nombre_temporal=nom_limpio,
            telefono_temporal=tel_extraido,
            tipo_reserva='MANUAL_TEMPORAL',
            estado='CONFIRMADA'
        )
        turno.cupo_actual = max(0, turno.cupo_actual - 1)
        turno.save()
        from backend_core.hooks import registry
        try:
            registry.execute('reserva_creada', res_manual)
        except Exception as ex_h:
            logger.warning(f"Error hook reserva_creada en crear_clase_y_agendar_alumna_duena: {ex_h}")

        accion_str = "Creé la nueva clase" if es_nueva else "En la clase"
        return f"✦ ¡Listo Deby! {accion_str} para el {dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs y aparté una camilla para '{nom_limpio}' (alumna manual / sin app). Quedan {turno.cupo_actual} camillas libres."


@tool
def obtener_metricas_alumnas_duena(filtro: str = "") -> str:
    """
    Comando exclusivo para la dueña (Deby): informa la cantidad total de alumnas del estudio,
    cuántas tienen abono activo vigente, cuántas tienen el abono agotado, cuántas están inactivas
    y cuántas alumnas nuevas se registraron este mes.
    Parámetro:
    - filtro: Puede ser 'activas', 'agotadas', 'inactivas', 'nuevas' o vacío para el resumen completo.
    """
    today = timezone.localdate()
    total_alumnas = Usuario.objects.filter(rol='CLIENTE', is_active=True).count()

    try:
        from plugins.membresias.backend.models import Suscripcion
        subs_activas = Suscripcion.objects.filter(
            usuario__rol='CLIENTE',
            estado='ACTIVO',
            fecha_vencimiento__gte=today
        ).values('usuario').distinct().count()

        subs_agotadas = Suscripcion.objects.filter(
            usuario__rol='CLIENTE',
            estado='AGOTADO',
            fecha_vencimiento__gte=today
        ).values('usuario').distinct().count()
    except Exception:
        subs_activas = 0
        subs_agotadas = 0

    sin_abono = max(0, total_alumnas - subs_activas - subs_agotadas)

    nuevas_mes = Usuario.objects.filter(
        rol='CLIENTE',
        created_at__year=today.year,
        created_at__month=today.month
    ).count()

    return f"""✦ Estado Poblacional de Alumnas (Violett Pilates):
• Total de alumnas registradas: {total_alumnas}
• Con membresía activa vigente: {subs_activas} alumnas
• Con abono agotado (pendientes de renovar): {subs_agotadas} alumnas
• Sin abono activo o inactivas: {sin_abono} alumnas
• Nuevas alumnas sumadas este mes: {nuevas_mes}

¿Te gustaría que te pase la lista de alumnas para renovar o consultar la ficha de alguna en particular?"""


@tool
def ajustar_creditos_alumna_duena(nombre_o_tel_alumna: str, cantidad_creditos: int = 1, motivo: str = "Ajuste manual de la dueña", creditos_exactos: int = None) -> str:
    """
    Comando exclusivo para la dueña (Deby): suma o resta clases individuales al abono de una alumna puntual
    (ej: para regalarle una clase de cortesía, compensación, descontar clases o fijar un saldo exacto).
    Parámetros:
    - nombre_o_tel_alumna: Nombre, apellido o teléfono de la alumna.
    - cantidad_creditos: Número positivo para sumar clases (ej: 1, 2) o negativo para restar (ej: -1, -2).
    - motivo: Razón del ajuste (opcional).
    - creditos_exactos: Número exacto de créditos disponibles que deben quedarle (opcional, ej: 2). Si se pasa, fija los créditos directamente a ese número.
    """
    alumna, matches, err = buscar_alumna_flexible(nombre_o_tel_alumna)
    if err == "multiples":
        accion_desc = f"fijar en {creditos_exactos} crédito(s)" if creditos_exactos is not None else (f"sumarle {cantidad_creditos} clase(s)" if cantidad_creditos > 0 else f"restarle {abs(cantidad_creditos)} clase(s)")
        return formatear_opciones_human_in_the_loop(nombre_o_tel_alumna, matches, accion_desc)
    elif not alumna:
        return f"✦ No encontré a ninguna alumna registrada con '{nombre_o_tel_alumna}' en Violett Pilates."

    try:
        from plugins.membresias.backend.models import Suscripcion
        from core.models import Reserva
        sub = Suscripcion.objects.filter(usuario=alumna, estado__in=['ACTIVO', 'AGOTADO', 'VENCIDO']).order_by('-fecha_inicio').first()
        if not sub:
            sub = Suscripcion.objects.filter(usuario=alumna).order_by('-fecha_inicio').first()
        if not sub:
            return f"✦ {alumna.nombre} {alumna.apellido} no tiene ningún abono registrado en este momento para ajustarle clases."

        # Calcular reservas tomadas y pendientes actuales de este ciclo
        now = timezone.localtime()
        today = now.date()
        now_time = now.time()
        qs_base = Reserva.objects.filter(usuario=alumna).filter(
            Q(consumo_suscripcion__suscripcion=sub) |
            (
                Q(consumo_suscripcion__isnull=True) &
                Q(turno__fecha__gte=sub.fecha_inicio, turno__fecha__lte=sub.fecha_vencimiento)
            )
        )
        clases_pendientes = qs_base.filter(
            estado='CONFIRMADA',
            turno__fecha__lte=sub.fecha_vencimiento
        ).filter(
            Q(turno__fecha__gt=today) |
            Q(turno__fecha=today, turno__hora_inicio__gte=now_time)
        ).count()
        clases_tomadas = qs_base.filter(
            estado__in=['TOMADA', 'AUSENTE'],
            turno__fecha__lte=sub.fecha_vencimiento
        ).count()

        clases_base = sub.plan.cantidad_clases

        if creditos_exactos is not None:
            nuevo_restantes = max(0, int(creditos_exactos))
            sub.ajuste_creditos = nuevo_restantes + (clases_tomadas + clases_pendientes) - clases_base
            sub.clases_restantes = nuevo_restantes
            operacion = f"fijé en {nuevo_restantes}"
        else:
            ajuste_actual = getattr(sub, 'ajuste_creditos', 0) or 0
            sub.ajuste_creditos = ajuste_actual + cantidad_creditos
            clases_totales = max(0, clases_base + sub.ajuste_creditos)
            sub.clases_restantes = max(0, clases_totales - (clases_tomadas + clases_pendientes))
            operacion = f"sumé {cantidad_creditos}" if cantidad_creditos > 0 else f"resté {abs(cantidad_creditos)}"

        if sub.clases_restantes > 0 and sub.estado in ['AGOTADO', 'VENCIDO']:
            sub.estado = 'ACTIVO'
        elif sub.clases_restantes == 0 and sub.estado == 'ACTIVO':
            sub.estado = 'AGOTADO'

        if sub.fecha_vencimiento and sub.fecha_vencimiento < timezone.localdate():
            sub.fecha_vencimiento = timezone.localdate() + datetime.timedelta(days=30)

        sub.save(update_fields=['ajuste_creditos', 'clases_restantes', 'estado', 'fecha_vencimiento'])

        nombre_completo = f"{alumna.nombre} {alumna.apellido}".strip()
        return f"✦ ¡Listo Deby! Le {operacion} clase(s) a {nombre_completo}. Ahora tiene {sub.clases_restantes} clase(s) disponibles en su {sub.plan.nombre} (Vence el {sub.fecha_vencimiento.strftime('%d/%m/%Y')})."
    except Exception as e:
        return f"✦ Ocurrió un error al actualizar los créditos: {e}"


@tool
def consultar_esquema_fijo_alumna(nombre_o_tel_alumna: str) -> str:
    """
    Comando para la dueña: consulta qué días y horarios fijos semanales tiene asignados una alumna en la grilla.
    """
    alumna, matches, err = buscar_alumna_flexible(nombre_o_tel_alumna)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(nombre_o_tel_alumna, matches, "ver su esquema fijo")
    elif not alumna:
        return f"✦ No encontré a ninguna alumna registrada como '{nombre_o_tel_alumna}' en Violett Pilates."

    try:
        from plugins.recurrencias.backend.models import Recurrencia
        recs = Recurrencia.objects.filter(usuario=alumna, is_active=True).select_related('clase').order_by('dia_semana', 'hora_inicio')
    except Exception:
        recs = []

    nombre_comp = f"{alumna.nombre} {alumna.apellido}".strip()
    if not recs:
        return f"✦ {nombre_comp} no tiene ningún horario fijo semanal asignado en este momento."

    dias_nombres = {1: 'Lunes', 2: 'Martes', 3: 'Miércoles', 4: 'Jueves', 5: 'Viernes', 6: 'Sábado', 7: 'Domingo'}
    lineas = [f"✦ Esquema Fijo Semanal: {nombre_comp}"]
    for r in recs:
        dia_txt = dias_nombres.get(r.dia_semana, f'Día {r.dia_semana}')
        hora_txt = r.hora_inicio.strftime('%H:%M')
        lineas.append(f"  • {dia_txt} a las {hora_txt} hs ({r.clase.nombre})")

    return "\n".join(lineas)


@tool
def asignar_horario_fijo_alumna(nombre_o_tel_alumna: str, dia_semana_str: str, hora_str: str) -> str:
    """
    Comando para la dueña: asigna un horario fijo semanal a una alumna en la grilla del Esquema Semanal
    (ej: 'poner fija a Alex los sábados a las 11hs', 'horario fijo para Marcela martes 18hs', 'poné fija a Norma (sin app / manual) los martes 18hs').
    Soporta tanto alumnas registradas con app como alumnas manuales sin app (+ 1 manual en el esquema).
    Parámetros:
    - nombre_o_tel_alumna: Nombre de la alumna o 'alumna manual'.
    - dia_semana_str: 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'.
    - hora_str: Hora de inicio (ej: '11:00', '18', '19:30', '15;30').
    """
    patron_manual = r'[\(\[\{]?(?:que\s+|q\s+)?(?:manual|manuales|sin\s+app|no\s+tiene\s+app|sin\s+cuenta|de\s+prueba|invitada|externa|alumna\s+manual)[\)\]\}]?'
    es_manual = bool(re.search(patron_manual, nombre_o_tel_alumna, re.IGNORECASE))
    nom_limpio = re.sub(patron_manual, '', nombre_o_tel_alumna, flags=re.IGNORECASE).strip()
    if not nom_limpio:
        nom_limpio = nombre_o_tel_alumna.strip()

    alumna = None
    if not es_manual:
        alumna, matches, err = buscar_alumna_flexible(nom_limpio)
        if err == "multiples":
            return formatear_opciones_human_in_the_loop(nom_limpio, matches, f"asignarle horario fijo {dia_semana_str} {hora_str}")

    dias_map = {
        'lunes': 1, 'martes': 2, 'miercoles': 3, 'miércoles': 3,
        'jueves': 4, 'viernes': 5, 'sabado': 6, 'sábado': 6, 'domingo': 7
    }
    dia_num = 1
    for d_nombre, d_val in dias_map.items():
        if d_nombre in dia_semana_str.lower():
            dia_num = d_val
            break

    hora_clean = normalizar_hora_str(hora_str, dia_semana_str)

    try:
        from core.models import Clase
        from plugins.recurrencias.backend.models import Recurrencia
        from plugins.membresias.backend.models import Suscripcion
        from plugins.recurrencias.backend.services import auto_agendar_recurrencias_usuario

        clase_reformer = Clase.objects.filter(is_active=True).first()
        if not clase_reformer:
            return "No hay clases activas en el sistema para asociar la recurrencia."

        rec, created = Recurrencia.objects.get_or_create(
            usuario=alumna,
            nombre_temporal=nom_limpio if not alumna else '',
            clase=clase_reformer,
            dia_semana=dia_num,
            hora_inicio=hora_clean,
            defaults={'is_active': True}
        )
        if not created and not rec.is_active:
            rec.is_active = True
            rec.save(update_fields=['is_active'])

        # Asegurar que la clase exista en el Esquema Semanal (PlantillaTurno) para que la web lo muestre y genere turnos
        from core.models import PlantillaTurno
        from core.services import generar_turnos_desde_plantillas
        h_i, m_i = map(int, hora_clean.split(':'))
        h_f = (h_i + 1) % 24
        t_inicio = datetime.time(h_i, m_i)
        t_fin = datetime.time(h_f, m_i)
        plantilla, p_created = PlantillaTurno.objects.get_or_create(
            clase=clase_reformer,
            dia_semana=dia_num,
            hora_inicio=t_inicio,
            defaults={'hora_fin': t_fin, 'is_active': True}
        )
        if not p_created and not plantilla.is_active:
            plantilla.is_active = True
            plantilla.save(update_fields=['is_active'])

        generar_turnos_desde_plantillas()

        dias_nombres = {1: 'Lunes', 2: 'Martes', 3: 'Miércoles', 4: 'Jueves', 5: 'Viernes', 6: 'Sábado', 7: 'Domingo'}
        dia_display = dias_nombres.get(dia_num, dia_semana_str)

        if not alumna:
            return f"✦ ¡Listo Deby! ✦ Dejé a *{nom_limpio}* registrada fija en el Esquema Semanal los *{dia_display} a las {hora_clean} hs* (alumna manual / sin app). El sistema le reservará su camilla automáticamente todas las semanas."

        nombre_comp = f"{alumna.nombre} {alumna.apellido}".strip()
        sub = Suscripcion.objects.filter(usuario=alumna, estado='ACTIVO').order_by('-fecha_inicio').first()
        agendadas = 0
        if sub:
            agendadas = auto_agendar_recurrencias_usuario(alumna, sub)

        msg_extra = f" Además, agendé automáticamente {agendadas} clase(s) en sus turnos próximos." if agendadas > 0 else ""
        try:
            from plugins.comunicaciones.backend.whatsapp_service import notificar_horario_fijo_alumna
            notificar_horario_fijo_alumna(alumna, dia_num, hora_clean, "Pilates Reformer", "", "asignado")
        except Exception as ex_notif:
            logger.warning(f"Error notificando horario fijo a alumna: {ex_notif}")
        return f"✦ ¡Listo Deby! ✦ Le asigné a {nombre_comp} el horario fijo semanal de los *{dia_display} a las {hora_clean} hs*.{msg_extra} Le enviamos la confirmación por WhatsApp 🌸."
    except Exception as e:
        return f"✦ Ocurrió un error al guardar el horario fijo: {e}"


@tool
def dar_baja_horario_fijo_alumna(nombre_o_tel_alumna: str, dia_semana_str: str = "", hora_str: str = "") -> str:
    """
    Comando para la dueña: desactiva los horarios fijos semanales de una alumna
    (ej: 'sacale el horario fijo a Alex', 'dar de baja la recurrencia de Marcela').
    """
    patron_manual = r'[\(\[\{]?(?:que\s+|q\s+)?(?:manual|manuales|sin\s+app|no\s+tiene\s+app|sin\s+cuenta|de\s+prueba|invitada|externa|alumna\s+manual)[\)\]\}]?'
    nom_limpio = re.sub(patron_manual, '', nombre_o_tel_alumna, flags=re.IGNORECASE).strip()
    if not nom_limpio:
        nom_limpio = nombre_o_tel_alumna.strip()

    alumna, matches, err = buscar_alumna_flexible(nom_limpio)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(nom_limpio, matches, "desactivar su horario fijo")

    try:
        from plugins.recurrencias.backend.models import Recurrencia
        if alumna:
            qs = Recurrencia.objects.filter(usuario=alumna, is_active=True)
        else:
            qs = Recurrencia.objects.filter(nombre_temporal__icontains=nom_limpio, is_active=True)

        cant = qs.count()
        if cant == 0:
            nom_mostrar = f"{alumna.nombre} {alumna.apellido}".strip() if alumna else nom_limpio
            return f"✦ {nom_mostrar} no tiene ningún horario fijo semanal activo."

        recs_list = list(qs.select_related('clase'))
        qs.update(is_active=False)
        nom_mostrar = f"{alumna.nombre} {alumna.apellido}".strip() if alumna else nom_limpio
        if alumna and recs_list:
            try:
                from plugins.comunicaciones.backend.whatsapp_service import notificar_horario_fijo_alumna
                for r in recs_list:
                    h_str = r.hora_inicio.strftime('%H:%M') if hasattr(r.hora_inicio, 'strftime') else str(r.hora_inicio)
                    clase_nom = r.clase.nombre if getattr(r, 'clase', None) else "Pilates Reformer"
                    notificar_horario_fijo_alumna(alumna, r.dia_semana, h_str, clase_nom, "", "dada_de_baja")
            except Exception as ex_notif:
                logger.warning(f"Error notificando baja horario fijo: {ex_notif}")
        return f"✦ ¡Listo Deby! Desactivé los {cant} horario(s) fijo(s) de {nom_mostrar} en el Esquema Semanal."
    except Exception as e:
        return f"✦ Error desactivando horario fijo: {e}"


@tool
def apartar_camilla_duena(fecha_o_dia: str, hora_str: str, motivo: str = "Reserva de dirección / Mantenimiento") -> str:
    """
    Comando para la dueña: bloquea o aparta una camilla puntual en un turno específico para que ninguna alumna la pueda reservar
    (ej: 'apartá una camilla mañana a las 18hs', 'bloqueá una camilla el sábado a las 11hs por mantenimiento').
    """
    target_date = resolver_fecha(fecha_o_dia)
    hora_clean = hora_str.lower().replace('hs', '').replace('h', '').strip()
    if ':' not in hora_clean:
        try:
            h_int = int(re.search(r'\d+', hora_clean).group(0))
            hora_clean = f"{h_int:02d}:00"
        except Exception:
            hora_clean = "18:00"

    t = Turno.objects.filter(fecha=target_date, hora_inicio__startswith=hora_clean[:2]).first()
    if not t:
        return f"✦ No encontré un turno programado a las {hora_str} para el {target_date.strftime('%d/%m/%Y')}."

    if t.cupo_actual <= 0:
        return f"✦ En ese turno ya no quedan camillas disponibles para bloquear (ocupación al 100%)."

    try:
        from core.models import Reserva
        Reserva.objects.create(
            turno=t,
            tipo_reserva='BLOQUEO',
            nombre_temporal=motivo,
            estado='CONFIRMADA'
        )
        t.cupo_actual = max(0, t.cupo_actual - 1)
        t.save()
        return f"✦ ¡Listo Deby! ✦ Aparté 1 camilla en el turno del {target_date.strftime('%d/%m/%Y')} a las {t.hora_inicio.strftime('%H:%M')} hs (Motivo: *{motivo}*). Quedan {t.cupo_actual} camilla(s) libre(s) para alumnas."
    except Exception as e:
        return f"✦ Error al bloquear la camilla: {e}"


@tool
def liberar_camilla_bloqueada_duena(fecha_o_dia: str, hora_str: str) -> str:
    """
    Comando para la dueña: desbloquea una camilla apartada previamente en un turno, devolviéndola al cupo disponible.
    """
    target_date = resolver_fecha(fecha_o_dia)
    hora_clean = hora_str.lower().replace('hs', '').replace('h', '').strip()
    if ':' not in hora_clean:
        try:
            h_int = int(re.search(r'\d+', hora_clean).group(0))
            hora_clean = f"{h_int:02d}:00"
        except Exception:
            hora_clean = "18:00"

    t = Turno.objects.filter(fecha=target_date, hora_inicio__startswith=hora_clean[:2]).first()
    if not t:
        return f"✦ No encontré el turno de las {hora_str} para el {target_date.strftime('%d/%m/%Y')}."

    try:
        from core.models import Reserva
        res_bloqueo = Reserva.objects.filter(turno=t, tipo_reserva='BLOQUEO', estado='CONFIRMADA').first()
        if not res_bloqueo:
            return f"✦ No hay ninguna camilla bloqueada en ese turno."

        res_bloqueo.estado = 'CANCELADA_TIEMPO'
        res_bloqueo.save()
        t.cupo_actual += 1
        t.save()
        return f"✦ ¡Listo Deby! Liberé la camilla bloqueada. Ahora hay {t.cupo_actual} camilla(s) disponible(s) en ese horario."
    except Exception as e:
        return f"✦ Error al liberar la camilla: {e}"


@tool
def dar_baja_plan_alumna_duena(nombre_o_tel_alumna: str) -> str:
    """
    Comando para la dueña: da de baja definitivamente el plan activo de una alumna y cancela sus turnos futuros agendados
    (ej: 'dar de baja el plan de Alex', 'cancelale el abono a Marcela').
    """
    alumna, matches, err = buscar_alumna_flexible(nombre_o_tel_alumna)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(nombre_o_tel_alumna, matches, "dar de baja su plan")
    elif not alumna:
        return f"✦ No encontré a ninguna alumna registrada como '{nombre_o_tel_alumna}' en Violett Pilates."

    try:
        from plugins.membresias.backend.models import Suscripcion
        from core.models import Reserva
        today = timezone.localdate()

        subs = Suscripcion.objects.filter(usuario=alumna, estado__in=['ACTIVO', 'AGOTADO'])
        if not subs.exists():
            return f"✦ {alumna.nombre} {alumna.apellido} no tiene ningún abono activo para dar de baja."

        subs.update(estado='VENCIDO', clases_restantes=0)

        futuras = Reserva.objects.filter(usuario=alumna, turno__fecha__gte=today, estado='CONFIRMADA')
        cant_turnos = futuras.count()
        for r in futuras:
            r.estado = 'CANCELADA_TIEMPO'
            r.save()
            t = r.turno
            t.cupo_actual += 1
            t.save()

        nombre_comp = f"{alumna.nombre} {alumna.apellido}".strip()
        msg_turnos = f" y se liberaron {cant_turnos} clase(s) agendadas a futuro" if cant_turnos > 0 else ""
        return f"✦ ¡Listo Deby! ✦ Di de baja el abono de {nombre_comp}{msg_turnos}. Su ficha quedó sin abono activo."
    except Exception as e:
        return f"✦ Error al dar de baja el plan: {e}"


@tool
def consultar_ultimas_resenas_duena() -> str:
    """
    Comando para la dueña: consulta las últimas opiniones, calificaciones de estrellas y testimonios dejados por las alumnas en la web.
    """
    try:
        from plugins.resenas.backend.models import Resena
        from django.db.models import Avg
        resenas = Resena.objects.select_related('usuario').order_by('-fecha')[:5]
        if not resenas.exists():
            return "✦ Por el momento no se han registrado reseñas de alumnas en la plataforma web."

        total_resenas = Resena.objects.count()
        promedio = Resena.objects.aggregate(Avg('estrellas'))['estrellas__avg'] or 5.0

        lineas = [
            f"✦ Opiniones y Reseñas de Alumnas (Violett Pilates):",
            f"• Promedio general: {promedio:.1f} / 5.0 ★ (de {total_resenas} opiniones)",
            f"\nÚltimos testimonios recibidos:"
        ]

        for r in resenas:
            u_nom = f"{r.usuario.nombre} {r.usuario.apellido}".strip() if r.usuario else "Alumna"
            estrellas_str = "★" * r.estrellas + "☆" * (5 - r.estrellas)
            fecha_str = r.fecha.strftime('%d/%m/%Y') if hasattr(r, 'fecha') and r.fecha else ""
            txt = f"_{r.mensaje}_" if r.mensaje else "Sin comentario escrito"
            lineas.append(f"• *{u_nom}* ({estrellas_str}) - {fecha_str}\n  {txt}")

        return "\n".join(lineas)
    except Exception as e:
        return f"✦ Ocurrió un error al consultar las reseñas: {e}"


@tool
def agregar_horario_esquema_semanal_duena(dia_semana_str: str, hora_str: str, nombre_profesora: str = "", nombre_o_tel_alumna: str = "") -> str:
    """
    Comando exclusivo de la dueña (Deby) para agregar un horario fijo al ESQUEMA SEMANAL (esqueleto del negocio).
    Crea la plantilla recurrente para que todos los días de esa semana (ej: todos los sábados del mes) se generen automáticamente
    con sus camillas libres en la Agenda web, asigna la profesora a cargo, y opcionalmente inscribe de forma fija a una alumna.
    Parámetros:
    - dia_semana_str: Día de la semana (ej: 'sábado', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes').
    - hora_str: Hora de inicio (ej: '17:00', '17hs', '5 de la tarde').
    - nombre_profesora: Nombre de la profesora asignada (ej: 'Emiliana', 'Brian'). Opcional.
    - nombre_o_tel_alumna: Nombre o teléfono de la alumna a dejar fija en ese horario. Opcional.
    """
    dias_map = {
        'lunes': 1, 'martes': 2, 'miercoles': 3, 'miércoles': 3,
        'jueves': 4, 'viernes': 5, 'sabado': 6, 'sábado': 6, 'domingo': 7
    }
    dia_num = 6
    for d_nom, d_v in dias_map.items():
        if d_nom in dia_semana_str.lower():
            dia_num = d_v
            break

    hora_clean = normalizar_hora_str(hora_str, dia_semana_str)
    h_i, m_i = map(int, hora_clean.split(':'))
    h_f = (h_i + 1) % 24
    t_inicio = datetime.time(h_i, m_i)
    t_fin = datetime.time(h_f, m_i)

    try:
        from core.models import Clase, PlantillaTurno, Turno
        clase_obj = Clase.objects.filter(is_active=True).first()
        if not clase_obj:
            return "✦ No hay una disciplina activa en el sistema para asociar la nueva plantilla."

        plantilla, created = PlantillaTurno.objects.get_or_create(
            clase=clase_obj,
            dia_semana=dia_num,
            hora_inicio=t_inicio,
            defaults={'hora_fin': t_fin, 'is_active': True}
        )
        if not created and not plantilla.is_active:
            plantilla.is_active = True
            plantilla.save(update_fields=['is_active'])

        prof_obj = None
        if nombre_profesora and nombre_profesora.strip():
            try:
                from plugins.profesores.backend.models import Profesor, PlantillaProfesor
                for p in Profesor.objects.filter(is_active=True).select_related('usuario'):
                    nom_full = f"{p.usuario.nombre} {p.usuario.apellido}".lower()
                    if nombre_profesora.lower() in nom_full:
                        prof_obj = p
                        break
                if prof_obj:
                    PlantillaProfesor.objects.update_or_create(
                        plantilla=plantilla,
                        defaults={'profesor': prof_obj}
                    )
            except Exception as ep:
                logger.warning(f"Error asignando profesor a plantilla: {ep}")

        # Generar turnos para los próximos 30 días en base a la plantilla
        from core.services import generar_turnos_desde_plantillas
        generar_turnos_desde_plantillas()

        # Sincronizar todos los turnos futuros de este día y horario con la profesora asignada
        hoy = timezone.localdate()
        turnos_coincidentes = Turno.objects.filter(
            clase=clase_obj,
            hora_inicio=t_inicio,
            fecha__gte=hoy
        ).exclude(estado='CANCELADO')
        for tc in turnos_coincidentes:
            if tc.fecha.isoweekday() == dia_num:
                if not tc.plantilla_id:
                    tc.plantilla = plantilla
                    tc.save(update_fields=['plantilla'])
                if prof_obj:
                    try:
                        from plugins.profesores.backend.models import TurnoProfesor
                        TurnoProfesor.objects.update_or_create(
                            turno=tc,
                            defaults={'profesor': prof_obj}
                        )
                    except Exception:
                        pass

        alumna_msg = ""
        if nombre_o_tel_alumna and nombre_o_tel_alumna.strip():
            alumna, matches, err = buscar_alumna_flexible(nombre_o_tel_alumna)
            if err == "multiples":
                return formatear_opciones_human_in_the_loop(
                    nombre_o_tel_alumna,
                    matches,
                    f"agregar al esquema semanal los {dia_semana_str} {hora_clean} hs"
                )
            if alumna:
                from plugins.recurrencias.backend.models import Recurrencia
                from plugins.recurrencias.backend.services import auto_agendar_recurrencias_usuario
                from plugins.membresias.backend.models import Suscripcion

                rec, r_created = Recurrencia.objects.get_or_create(
                    usuario=alumna,
                    clase=clase_obj,
                    dia_semana=dia_num,
                    hora_inicio=t_inicio,
                    defaults={'is_active': True}
                )
                if not r_created and not rec.is_active:
                    rec.is_active = True
                    rec.save(update_fields=['is_active'])

                sub = Suscripcion.objects.filter(usuario=alumna, estado='ACTIVO').order_by('-fecha_inicio').first()
                agendadas = 0
                if sub:
                    agendadas = auto_agendar_recurrencias_usuario(alumna, sub)
                alumna_msg = f"\n• *Alumna inscripta:* {alumna.nombre} {alumna.apellido} (se aseguraron automáticamente sus clases fijas de todos los sábados del mes en la Agenda)."

        dias_es = {1: 'Lunes', 2: 'Martes', 3: 'Miércoles', 4: 'Jueves', 5: 'Viernes', 6: 'Sábado', 7: 'Domingo'}
        dia_display = dias_es.get(dia_num, dia_semana_str.capitalize())
        prof_msg = f"\n• *Profesora a cargo:* {prof_obj.usuario.nombre} {prof_obj.usuario.apellido}" if prof_obj else ""

        return (
            f"✦ ¡Listo Deby! ✦\n\n"
            f"Cargué el nuevo horario al *Esquema Semanal*:\n"
            f"• *Día y horario fijo:* Todos los {dia_display}s a las {hora_clean} hs"
            f"{prof_msg}"
            f"{alumna_msg}\n"
            f"• *Estado:* Ya figura en el Esquema del panel web y los turnos de todos los {dia_display}s del mes quedaron generados en la Agenda."
        )
    except Exception as e:
        return f"✦ Ocurrió un error al agregar el horario al esquema: {e}"


@tool
def consultar_esquema_semanal_completo_duena(dia_semana_str: str = "") -> str:
    """
    Comando para la dueña: consulta la grilla completa del ESQUEMA SEMANAL (todas las clases fijas del estudio cargadas en la web).
    """
    try:
        from core.models import PlantillaTurno
        qs = PlantillaTurno.objects.filter(is_active=True).select_related('clase').order_by('dia_semana', 'hora_inicio')

        dias_map = {
            'lunes': 1, 'martes': 2, 'miercoles': 3, 'miércoles': 3,
            'jueves': 4, 'viernes': 5, 'sabado': 6, 'sábado': 6, 'domingo': 7
        }
        if dia_semana_str:
            for d_n, d_v in dias_map.items():
                if d_n in dia_semana_str.lower():
                    qs = qs.filter(dia_semana=d_v)
                    break

        if not qs.exists():
            return "✦ No hay horarios fijos cargados en el Esquema Semanal para ese período."

        dias_es = {1: 'Lunes', 2: 'Martes', 3: 'Miércoles', 4: 'Jueves', 5: 'Viernes', 6: 'Sábado', 7: 'Domingo'}
        lineas = ["✦ *Esquema Semanal de Violett Pilates:*\n"]
        dia_actual = None
        for p in qs:
            if p.dia_semana != dia_actual:
                dia_actual = p.dia_semana
                lineas.append(f"\n*{dias_es.get(p.dia_semana, f'Día {p.dia_semana}')}*")

            prof_txt = "Sin profesor asignado"
            try:
                from plugins.profesores.backend.models import PlantillaProfesor
                pp = PlantillaProfesor.objects.filter(plantilla_id=p.id).select_related('profesor__usuario').first()
                if pp and pp.profesor and pp.profesor.usuario:
                    prof_txt = f"Prof. {pp.profesor.usuario.nombre} {pp.profesor.usuario.apellido}".strip()
            except Exception:
                pass

            hora_fmt = p.hora_inicio.strftime('%H:%M')
            lineas.append(f"  • {hora_fmt} hs — {p.clase.nombre} ({prof_txt})")

        return "\n".join(lineas)
    except Exception as e:
        return f"✦ Ocurrió un error al consultar el esquema: {e}"


@tool
def dar_baja_horario_esquema_semanal_duena(dia_semana_str: str, hora_str: str) -> str:
    """
    Comando para la dueña: elimina definitivamente un horario fijo del ESQUEMA SEMANAL en la web
    y cancela/elimina automáticamente todas las clases futuras generadas en la Agenda para ese horario.
    """
    dias_map = {
        'lunes': 1, 'martes': 2, 'miercoles': 3, 'miércoles': 3,
        'jueves': 4, 'viernes': 5, 'sabado': 6, 'sábado': 6, 'domingo': 7
    }
    dia_num = 1
    for d_nom, d_v in dias_map.items():
        if d_nom in dia_semana_str.lower():
            dia_num = d_v
            break

    hora_clean = normalizar_hora_str(hora_str, dia_semana_str)
    try:
        from core.models import PlantillaTurno, Turno
        from django.utils import timezone
        h_i, m_i = map(int, hora_clean.split(':'))
        t_inicio = datetime.time(h_i, m_i)
        
        # Buscar plantilla (activa o inactiva)
        plantilla = PlantillaTurno.objects.filter(dia_semana=dia_num, hora_inicio=t_inicio).first()
        now = timezone.localdate()
        clase_id = plantilla.clase_id if plantilla else None

        from backend_core.hooks import registry
        
        # 1. Hook para desactivar recurrencias de alumnas
        if clase_id:
            try:
                registry.execute(
                    "after_slot_destroyed", 
                    {}, 
                    clase_id=clase_id, 
                    dia_semana=dia_num, 
                    hora_inicio=t_inicio
                )
            except Exception as eh:
                logger.warning(f"Error en hook after_slot_destroyed: {eh}")

        # 2. Eliminar o cancelar todas las clases futuras en la Agenda para ese día y horario
        future_filter = {'fecha__gte': now, 'hora_inicio': t_inicio}
        if clase_id:
            future_filter['clase_id'] = clase_id
        target_turnos = [t for t in Turno.objects.filter(**future_filter) if t.fecha.isoweekday() == dia_num]
        
        total_turnos_borrados = 0
        total_reservas_devueltas = 0
        for t in target_turnos:
            for r in t.reservas.filter(estado__in=['CONFIRMADA', 'PENDIENTE']):
                r.estado = 'CANCELADA_TIEMPO'
                r.save(update_fields=['estado'])
                total_reservas_devueltas += 1
                try:
                    registry.execute('reserva_cancelada_a_tiempo', r)
                except Exception:
                    pass
            t.delete()
            total_turnos_borrados += 1

        # 3. Eliminar físicamente la plantilla para que desaparezca del frontend de Esquema
        if plantilla:
            plantilla.delete()
        else:
            PlantillaTurno.objects.filter(dia_semana=dia_num, hora_inicio=t_inicio).delete()

        dias_es = {1: 'Lunes', 2: 'Martes', 3: 'Miércoles', 4: 'Jueves', 5: 'Viernes', 6: 'Sábado', 7: 'Domingo'}
        dia_nom = dias_es.get(dia_num, dia_semana_str)
        return (
            f"✦ ¡Listo Deby! Di de baja el horario del Esquema Semanal para los *{dia_nom}s a las {hora_clean} hs* ✦\n\n"
            f"• *Esquema web:* Se eliminó del molde fijo (ya no aparece en la pantalla de Esquema).\n"
            f"• *Agenda diaria:* Se eliminaron {total_turnos_borrados} clase(s) futuras generadas para ese horario (ya no figuran en la Agenda).\n"
            f"• *Alumnas:* Se cancelaron y devolvieron los créditos de {total_reservas_devueltas} reserva(s) que estaban inscriptas."
        )
    except Exception as e:
        logger.error(f"Error dando de baja horario del esquema: {e}", exc_info=True)
        return f"✦ Ocurrió un error al dar de baja el horario del esquema: {e}"


@tool
def enviar_mensaje_whatsapp_alumna_duena(nombre_o_tel_alumna: str, mensaje: str) -> str:
    """
    Comando exclusivo de la dueña (Deby) para enviar un mensaje directo de WhatsApp a una alumna
    (ej: 'Mandale un mensaje a Alex avisándole que va a tener la clase a las 5 de la tarde con Emiliana').
    Parámetros:
    - nombre_o_tel_alumna: Nombre, apellido o teléfono de la alumna (o vacío si se refiere a la alumna activa en contexto).
    - mensaje: Contenido del mensaje, aviso o instrucción para la alumna.
    """
    alumna, matches, err = buscar_alumna_flexible(nombre_o_tel_alumna)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(nombre_o_tel_alumna, matches, f"enviarle el WhatsApp")
    elif not alumna:
        return f"✦ No encontré a ninguna alumna registrada como '{nombre_o_tel_alumna}' en Violett Pilates para enviarle el mensaje."

    clean_phone = getattr(alumna, 'telefono', None)
    if not clean_phone:
        try:
            from plugins.asistente.backend.models import ConversacionWhatsApp
            conv_prev = ConversacionWhatsApp.objects.filter(usuario=alumna).first()
            clean_phone = conv_prev.telefono if conv_prev else None
        except Exception:
            pass

    if not clean_phone:
        return f"✦ {alumna.nombre} {alumna.apellido} no tiene ningún número de teléfono registrado en el sistema."

    # Limpiar y formatear el mensaje con el tono cálido de Violett
    cuerpo = mensaje.strip()
    cuerpo = re.sub(r'^(?:avis[aá]ndole|dici[eé]ndole|comunic[aá]ndole|record[aá]ndole)\s+que\s+', '', cuerpo, flags=re.IGNORECASE)
    cuerpo = re.sub(r'^(?:mandale\s+un\s+mensaje\s+(?:a\s+[\w\s]+\s+)?(?:avis[aá]ndole\s+que|dici[eé]ndole\s+que|que)?)\s*', '', cuerpo, flags=re.IGNORECASE)
    cuerpo = re.sub(r'^(?:que|q)\s+', '', cuerpo, flags=re.IGNORECASE).strip()
    cuerpo = cuerpo[0].upper() + cuerpo[1:] if cuerpo else cuerpo

    nombre_dest = alumna.nombre or "Alumna"
    if any(k in cuerpo.lower() for k in ['¡hola', 'hola ', 'buenas']):
        texto_final = cuerpo
    else:
        texto_final = f"¡Hola {nombre_dest}! ✦ Te escribo desde Violett Pilates de parte de Deby: {cuerpo}"

    try:
        from plugins.comunicaciones.backend.whatsapp_service import WhatsAppClient
        client = WhatsAppClient()
        client.send_text_message(clean_phone, texto_final)

        from plugins.asistente.backend.models import ConversacionWhatsApp, MensajeWhatsAppLog
        conv_alumna = ConversacionWhatsApp.objects.filter(telefono=clean_phone).first()
        if not conv_alumna:
            conv_alumna = ConversacionWhatsApp.objects.create(
                telefono=clean_phone,
                usuario=alumna,
                rol_detectado='CLIENTE'
            )
        MensajeWhatsAppLog.objects.create(
            conversacion=conv_alumna,
            direccion='SALIENTE',
            agente_responsable='agente_direccion',
            texto=texto_final
        )
        return (
            f"✦ ¡Listo Deby! Le envié el mensaje de WhatsApp a {alumna.nombre} {alumna.apellido} ({clean_phone}) ✦\n\n"
            f"Le escribí:\n"
            f"\"{texto_final}\""
        )
    except Exception as e:
        return f"✦ Ocurrió un error al enviar el WhatsApp a {alumna.nombre}: {e}"


@tool
def reprogramar_o_mover_reserva_alumna_duena(nombre_o_tel_alumna: str, fecha_origen: str, hora_origen: str, fecha_destino: str, hora_destino: str) -> str:
    """
    Comando para la dueña: mueve, cambia o reprograma la clase de una alumna (registrada o manual) a otro día u horario
    (ej: 'Cambiale la clase a Alex del sábado 17hs para el sábado a las 18hs', 'Pasá a Martina de mañana 18hs a las 19hs', 'Mové a Carmen (manual) de mañana 18hs para el viernes 19hs').
    Automáticamente libera la camilla anterior y reserva la nueva.
    """
    patron_manual = r'[\(\[\{]?(?:que\s+|q\s+)?(?:manual|manuales|sin\s+app|no\s+tiene\s+app|sin\s+cuenta|de\s+prueba|invitada|externa|alumna\s+manual)[\)\]\}]?'
    nom_limpio = re.sub(patron_manual, '', nombre_o_tel_alumna, flags=re.IGNORECASE).strip()
    if not nom_limpio:
        nom_limpio = nombre_o_tel_alumna.strip()

    alumna, matches, err = buscar_alumna_flexible(nom_limpio)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(nom_limpio, matches, f"reprogramarle la clase")

    f_origen = resolver_fecha(fecha_origen)
    h_orig_clean = normalizar_hora_str(hora_origen, fecha_origen)
    h_orig_dt = resolver_hora(h_orig_clean) if h_orig_clean else None

    # Buscar reserva origen (registrada o manual)
    qs_res = Reserva.objects.filter(
        estado='CONFIRMADA',
        turno__fecha=f_origen
    ).select_related('turno', 'turno__clase')

    if alumna:
        qs_res = qs_res.filter(usuario=alumna)
    else:
        qs_res = qs_res.filter(nombre_temporal__icontains=nom_limpio)

    if h_orig_dt:
        qs_res = qs_res.filter(turno__hora_inicio__hour=h_orig_dt.hour, turno__hora_inicio__minute=h_orig_dt.minute)

    res_origen = qs_res.first()
    nom_mostrar = f"{alumna.nombre} {alumna.apellido}".strip() if alumna else nom_limpio
    if not res_origen:
        return f"✦ No encontré ninguna reserva confirmada de {nom_mostrar} para el {f_origen.strftime('%d/%m')} a las {h_orig_clean} hs."

    turno_anterior = res_origen.turno

    # Resolver turno destino
    f_destino = resolver_fecha(fecha_destino)
    h_dest_clean = normalizar_hora_str(hora_destino, fecha_destino)
    h_dest_dt = resolver_hora(h_dest_clean) if h_dest_clean else None

    # Asegurar turnos
    try:
        from core.services import generar_turnos_desde_plantillas
        generar_turnos_desde_plantillas()
    except Exception:
        pass

    qs_turno_dest = Turno.objects.filter(fecha=f_destino, estado='PROGRAMADO')
    if h_dest_dt:
        qs_turno_dest = qs_turno_dest.filter(hora_inicio__hour=h_dest_dt.hour, hora_inicio__minute=h_dest_dt.minute)

    turno_destino = qs_turno_dest.first()
    if not turno_destino:
        # Intentar crear turno si no existe
        from core.models import Clase
        clase_def = Clase.objects.filter(is_active=True).first()
        h_i, m_i = map(int, h_dest_clean.split(':'))
        t_ini = datetime.time(h_i, m_i)
        t_fin = datetime.time((h_i + 1) % 24, m_i)
        turno_destino = Turno.objects.create(
            clase=clase_def,
            fecha=f_destino,
            hora_inicio=t_ini,
            hora_fin=t_fin,
            cupo_actual=2,
            estado='PROGRAMADO'
        )

    if turno_destino.cupo_actual <= 0:
        return f"✦ La clase de destino ({f_destino.strftime('%d/%m')} a las {h_dest_clean} hs) ya no tiene camillas libres."

    with transaction.atomic():
        # Cancelar origen
        res_origen.estado = 'CANCELADA_TIEMPO'
        res_origen.save()
        turno_anterior.cupo_actual += 1
        turno_anterior.save()

        # Crear destino
        res_nueva = Reserva.objects.create(
            turno=turno_destino,
            usuario=alumna,
            nombre_temporal=nom_limpio if not alumna else getattr(res_origen, 'nombre_temporal', ''),
            telefono_temporal=getattr(res_origen, 'telefono_temporal', ''),
            tipo_reserva='MANUAL_TEMPORAL' if not alumna else 'REGISTRADO',
            estado='CONFIRMADA'
        )
        turno_destino.cupo_actual = max(0, turno_destino.cupo_actual - 1)
        turno_destino.save()

        # Mantener o vincular suscripción si aplica
        if alumna:
            try:
                from plugins.membresias.backend.models import ReservaMembresia
                rm = ReservaMembresia.objects.filter(reserva=res_origen).first()
                if rm:
                    ReservaMembresia.objects.create(reserva=res_nueva, suscripcion=rm.suscripcion)
                    rm.delete()
            except Exception:
                pass

    # Notificar a la alumna por WhatsApp si es registrada
    if alumna:
        try:
            from plugins.comunicaciones.backend.whatsapp_service import notificar_reprogramacion_alumna
            notificar_reprogramacion_alumna(alumna, turno_destino, turno_anterior)
        except Exception as ex_not:
            logger.warning(f"Error notificando reprogramación a {alumna.nombre}: {ex_not}")

    dias_semana = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
    dia_dest_nom = dias_semana[f_destino.weekday()]
    extra_txt = f"\n• Le envié un mensaje de WhatsApp a {nom_mostrar} confirmándole el cambio 🌸." if alumna else f" (alumna manual / sin app)."
    return (
        f"✦ ¡Listo Deby! Moví la clase de {nom_mostrar}:\n"
        f"• *Anterior:* {turno_anterior.fecha.strftime('%d/%m')} a las {turno_anterior.hora_inicio.strftime('%H:%M')} hs (camilla liberada)\n"
        f"• *Nuevo horario:* {dia_dest_nom} {f_destino.strftime('%d/%m')} a las {turno_destino.hora_inicio.strftime('%H:%M')} hs{extra_txt}"
    )


@tool
def mover_o_reprogramar_clase_completa_duena(
    fecha_origen: str,
    hora_origen: str,
    fecha_destino: str = "",
    hora_destino: str = "",
    avisar_alumnas: bool = True
) -> str:
    """
    Comando para la dueña: mueve o traslada una clase entera con todas sus alumnas inscriptas (tanto registradas como apartados manuales y alumnas con horario fijo recurrente) y su profesora
    a otro horario o fecha (ej: 'El lunes es feriado, necesito cambiar la clase de las 18 horas para las 10 de la mañana',
    'Pasar la clase del lunes 9 a las 18 horas para el lunes 9 a las 10 de la mañana con las mismas alumnas, la misma profesora').
    Automáticamente:
    1. Busca la clase original y todas las reservas (registradas, manuales y alumnas con recurrencia fija en ese día/horario).
    2. Crea o localiza la clase en el nuevo horario/fecha, conservando la profesora y disciplina.
    3. Traslada a todas las alumnas inscriptas sin cobrarles créditos adicionales ni perder apartados manuales.
    4. Cancela la clase del horario anterior para liberar la agenda.
    5. Actualiza exactamente los cupos de camillas para que refleje 100% la ocupación real.
    6. Envía un WhatsApp individual a cada alumna informando el traslado por feriado / reprogramación.
    """
    try:
        from core.models import Turno, Reserva, Clase, Usuario
    except ImportError:
        return "✦ Error interno: modelos del núcleo no disponibles."

    f_orig = resolver_fecha(fecha_origen)
    h_orig_clean = normalizar_hora_str(hora_origen, fecha_origen)
    h_orig_dt = resolver_hora(h_orig_clean) if h_orig_clean else None

    # Si fecha_destino no fue especificada o es vacía, asumimos la misma fecha_origen
    if not fecha_destino or not fecha_destino.strip() or fecha_destino.strip().lower() in ['mismo dia', 'mismo día', 'igual', 'el mismo']:
        f_dest = f_orig
    else:
        f_dest = resolver_fecha(fecha_destino)

    h_dest_clean = normalizar_hora_str(hora_destino, fecha_destino or fecha_origen)
    h_dest_dt = resolver_hora(h_dest_clean) if h_dest_clean else None

    if not h_orig_dt:
        return f"✦ No pude determinar la hora de origen ('{hora_origen}'). ¿A qué hora es la clase que querés cambiar?"
    if not h_dest_dt:
        return f"✦ No pude determinar la hora de destino ('{hora_destino}'). ¿A qué hora querés pasar la clase?"

    # 1. Buscar turno origen
    qs_orig = Turno.objects.filter(
        fecha=f_orig,
        hora_inicio__hour=h_orig_dt.hour,
        hora_inicio__minute=h_orig_dt.minute
    ).exclude(estado='CANCELADO').select_related('clase')

    turno_origen = qs_orig.first()
    if not turno_origen:
        turno_origen = Turno.objects.filter(
            fecha=f_orig,
            hora_inicio__hour=h_orig_dt.hour,
            hora_inicio__minute=h_orig_dt.minute
        ).first()

    if not turno_origen:
        return f"✦ No encontré ninguna clase programada para el {f_orig.strftime('%d/%m')} a las {h_orig_clean} hs."

    # Obtener profesora actual
    profesor_actual = None
    try:
        from plugins.profesores.backend.models import TurnoProfesor
        tp = TurnoProfesor.objects.filter(turno=turno_origen).select_related('profesor', 'profesor__usuario').first()
        if tp:
            profesor_actual = tp.profesor
    except Exception:
        pass

    # Obtener reservas activas en el turno origen (tanto registradas como manuales)
    reservas_confirmadas = list(Reserva.objects.filter(turno=turno_origen).exclude(estado__startswith='CANCELADA').select_related('usuario'))

    # Detectar también alumnas con Horario Fijo recurrente (Recurrencia) para este día y hora
    # (Muy importante: cubre alumnas como Nora cuyo plan haya vencido recientemente y por eso no tenían Reserva pre-creada)
    weekday = f_orig.isoweekday()
    alumnas_recurrentes_extra = []
    try:
        from plugins.recurrencias.backend.models import Recurrencia
        recs = Recurrencia.objects.filter(
            clase=turno_origen.clase,
            dia_semana=weekday,
            hora_inicio__hour=h_orig_dt.hour,
            hora_inicio__minute=h_orig_dt.minute,
            is_active=True
        ).select_related('usuario')
        for r in recs:
            if r.usuario and not any(res.usuario_id == r.usuario_id for res in reservas_confirmadas):
                alumnas_recurrentes_extra.append(r.usuario)
    except Exception as ex_rec:
        logger.warning(f"Error consultando recurrencias fijas en traslado: {ex_rec}")

    # 2. Buscar o crear turno destino
    qs_dest = Turno.objects.filter(
        fecha=f_dest,
        hora_inicio__hour=h_dest_dt.hour,
        hora_inicio__minute=h_dest_dt.minute
    ).exclude(estado='CANCELADO').first()

    if qs_dest:
        turno_destino = qs_dest
    else:
        clase_ref = turno_origen.clase
        h_i, m_i = h_dest_dt.hour, h_dest_dt.minute
        t_ini = datetime.time(h_i, m_i)
        t_fin = datetime.time((h_i + 1) % 24, m_i)
        turno_destino = Turno.objects.create(
            clase=clase_ref,
            fecha=f_dest,
            hora_inicio=t_ini,
            hora_fin=t_fin,
            cupo_actual=clase_ref.cupo_maximo,
            estado='PROGRAMADO'
        )

    # Asignar la misma profesora al turno destino si no tiene una
    if profesor_actual:
        try:
            from plugins.profesores.backend.models import TurnoProfesor
            TurnoProfesor.objects.update_or_create(
                turno=turno_destino,
                defaults={'profesor': profesor_actual}
            )
        except Exception as e_prof:
            logger.warning(f"Error reasignando profesora en turno destino: {e_prof}")

    # 3. Trasladar alumnas atómicamente
    alumnas_notificar = []
    nombres_trasladadas = []

    with transaction.atomic():
        # A) Trasladar reservas existentes (registradas y manuales)
        for res in reservas_confirmadas:
            res.estado = 'CANCELADA_TIEMPO'
            res.save(update_fields=['estado'])

            if res.usuario:
                res_nueva, _ = Reserva.objects.get_or_create(
                    turno=turno_destino,
                    usuario=res.usuario,
                    defaults={'estado': 'CONFIRMADA', 'tipo_reserva': res.tipo_reserva, 'es_recurrente': res.es_recurrente}
                )
                try:
                    from plugins.membresias.backend.models import ReservaMembresia
                    rm = ReservaMembresia.objects.filter(reserva=res).first()
                    if rm:
                        ReservaMembresia.objects.get_or_create(reserva=res_nueva, defaults={'suscripcion': rm.suscripcion})
                except Exception:
                    pass
                nombres_trasladadas.append(f"{res.usuario.nombre} {res.usuario.apellido}".strip())
                alumnas_notificar.append(res.usuario)
            else:
                # Alumna apartada manualmente sin cuenta
                Reserva.objects.create(
                    turno=turno_destino,
                    usuario=None,
                    nombre_temporal=res.nombre_temporal,
                    telefono_temporal=res.telefono_temporal,
                    tipo_reserva='MANUAL_TEMPORAL',
                    estado='CONFIRMADA'
                )
                nombres_trasladadas.append(f"{res.nombre_temporal} (manual)")

        # B) Trasladar alumnas con horario fijo recurrente que no tenían reserva puntual precreada (ej: plan por renovar como Nora)
        for u_rec in alumnas_recurrentes_extra:
            Reserva.objects.get_or_create(
                turno=turno_destino,
                usuario=u_rec,
                defaults={'estado': 'CONFIRMADA', 'tipo_reserva': 'REGISTRADO', 'es_recurrente': True}
            )
            saldo_info = ""
            try:
                from plugins.membresias.backend.models import Suscripcion
                susc = Suscripcion.objects.filter(usuario=u_rec, estado='ACTIVO').first()
                if not susc or susc.clases_restantes <= 0 or (susc.fecha_vencimiento and susc.fecha_vencimiento < f_dest):
                    saldo_info = " (recurrente - abono por renovar)"
            except Exception:
                pass
            nombres_trasladadas.append(f"{u_rec.nombre} {u_rec.apellido}".strip() + saldo_info)
            alumnas_notificar.append(u_rec)

        # Sincronizar cupo_actual real exacto del turno destino
        total_activas_dest = Reserva.objects.filter(turno=turno_destino).exclude(estado__startswith='CANCELADA').count()
        turno_destino.cupo_actual = max(0, turno_destino.clase.cupo_maximo - total_activas_dest)
        turno_destino.save(update_fields=['cupo_actual'])

        # Cancelar y liberar el turno origen
        turno_origen.estado = 'CANCELADO'
        turno_origen.cupo_actual = turno_origen.clase.cupo_maximo
        turno_origen.save(update_fields=['estado', 'cupo_actual'])

    # 4. Enviar WhatsApp a cada alumna registrada informando el cambio
    notificadas = []
    if avisar_alumnas and alumnas_notificar:
        try:
            from plugins.comunicaciones.backend.whatsapp_service import WhatsAppClient
            from plugins.asistente.backend.models import ConversacionWhatsApp, MensajeWhatsAppLog
            client = WhatsAppClient()
            profe_txt = f" con la profe {profesor_actual.nombre}" if profesor_actual else ""

            for al in alumnas_notificar:
                clean_phone = getattr(al, 'telefono', None)
                if not clean_phone:
                    continue
                texto_msg = (
                    f"¡Hola {al.nombre}! ✦ Te avisamos desde Violett Pilates que por feriado, "
                    f"tu clase del {f_orig.strftime('%d/%m')} a las {turno_origen.hora_inicio.strftime('%H:%M')} hs "
                    f"fue trasladada para las {turno_destino.hora_inicio.strftime('%H:%M')} hs{profe_txt}. "
                    f"¡Tu lugar ya quedó asegurado automáticamente! Nos vemos en el estudio 🌸."
                )
                try:
                    client.send_text_message(clean_phone, texto_msg)
                    conv_alumna = ConversacionWhatsApp.objects.filter(telefono=clean_phone).first()
                    if not conv_alumna:
                        conv_alumna = ConversacionWhatsApp.objects.create(
                            telefono=clean_phone,
                            usuario=al,
                            rol_detectado='CLIENTE'
                        )
                    MensajeWhatsAppLog.objects.create(
                        conversacion=conv_alumna,
                        direccion='SALIENTE',
                        agente_responsable='agente_direccion',
                        texto=texto_msg
                    )
                    notificadas.append(al.nombre)
                except Exception as ex_w:
                    logger.warning(f"No se pudo enviar WhatsApp a {al.nombre}: {ex_w}")
        except Exception as e_w:
            logger.warning(f"Error en bloque de notificación de traslado: {e_w}")

    # 5. Respuesta ejecutiva para Deby
    dias_semana = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
    dia_dest_nom = dias_semana[f_dest.weekday()]
    nombres_txt = ", ".join(nombres_trasladadas) if nombres_trasladadas else "Sin alumnas inscriptas"
    profe_nom = f"{profesor_actual.nombre} {profesor_actual.apellido}".strip() if profesor_actual else "Sin asignar"
    cupos_libres_txt = f"{turno_destino.cupo_actual} libre(s)" if turno_destino.cupo_actual > 0 else "Clase COMPLETA (0 libres)"

    res_final = (
        f"✦ ¡Listo Deby! Moví la clase completa con éxito ✦\n\n"
        f"• *Clase anterior:* {f_orig.strftime('%d/%m')} a las {turno_origen.hora_inicio.strftime('%H:%M')} hs (quedó CANCELADA y liberada)\n"
        f"• *Nuevo horario:* {dia_dest_nom} {f_dest.strftime('%d/%m')} a las {turno_destino.hora_inicio.strftime('%H:%M')} hs\n"
        f"• *Profesora:* {profe_nom}\n"
        f"• *Alumnas en la clase ({len(nombres_trasladadas)}):* {nombres_txt}\n"
        f"• *Disponibilidad:* {cupos_libres_txt}\n"
    )
    if notificadas:
        res_final += f"• Se les envió aviso por WhatsApp a: {', '.join(notificadas)} 🌸"

    return res_final


@tool
def cancelar_o_eliminar_clase_agenda_duena(
    fecha_str: str,
    hora_str: str = "",
    cancelar_futuras_recurrentes: bool = False,
    todas_las_del_dia: bool = False,
) -> str:
    """
    Comando exclusivo de la dueña (Deby) para cancelar, suspender o borrar una clase puntual,
    TODAS las clases de un día entero (ej: feriado o cierre puntual), o una clase recurrente de la AGENDA diaria.
    Úsalo cuando Deby pida:
    - Cancelar todas las clases de un día completo (ej: 'cancelá todas las clases de mañana lunes 7/12', 'martes 8/12 todas canceladas') -> pasar todas_las_del_dia=True (o hora_str="").
    - Borrar/cancelar una clase puntual (ej: 'borrá la clase del sábado 21 a las 17hs', 'cancelá hoy 18hs') -> pasar fecha_str y hora_str.
    - Borrar todas las clases futuras de un mismo día y horario -> pasar cancelar_futuras_recurrentes=True.

    Parámetros:
    - fecha_str: Fecha de la clase ('hoy', 'mañana', 'lunes', 'lunes 7/12', '2026-12-07', etc.)
    - hora_str: Horario de la clase ('17:00', '18hs', etc.). Dejar vacío "" o poner "todas" si se cancelan todas las del día.
    - cancelar_futuras_recurrentes: True solo si pide borrar ese día+horario de acá en adelante para siempre.
    - todas_las_del_dia: True cuando Deby pide cancelar/suspender TODAS las clases programadas de esa fecha completa.
    """
    try:
        from core.models import Turno, PlantillaTurno
        from django.utils import timezone
        from backend_core.hooks import registry

        target_date = resolver_fecha(fecha_str)
        dias_es = {1: 'Lunes', 2: 'Martes', 3: 'Miércoles', 4: 'Jueves', 5: 'Viernes', 6: 'Sábado', 7: 'Domingo'}
        dia_nom = dias_es.get(target_date.isoweekday(), 'Día')
        fecha_display = target_date.strftime('%d/%m/%Y')

        hora_raw = (hora_str or "").strip().lower()
        es_dia_completo = bool(todas_las_del_dia) or (
            not cancelar_futuras_recurrentes
            and hora_raw in ("", "todas", "todo", "todo el dia", "todo el día", "dia completo", "día completo")
        )

        # Cancelación de TODAS las clases de una fecha completa (ej. feriados o cierre del estudio)
        if es_dia_completo:
            turnos_dia = list(Turno.objects.filter(fecha=target_date).order_by('hora_inicio'))
            if not turnos_dia:
                return f"✦ No encontré clases programadas en la Agenda para el *{dia_nom} {fecha_display}*."

            horarios_cancelados = []
            total_devueltas = 0
            for t in turnos_dia:
                horarios_cancelados.append(t.hora_inicio.strftime('%H:%M'))
                for r in t.reservas.filter(estado__in=['CONFIRMADA', 'PENDIENTE']):
                    r.estado = 'CANCELADA_TIEMPO'
                    r.save(update_fields=['estado'])
                    total_devueltas += 1
                    try:
                        registry.execute('reserva_cancelada_a_tiempo', r)
                    except Exception:
                        pass
                t.delete()

            lista_hs = ", ".join(f"{h} hs" for h in horarios_cancelados)
            msg_alumnas = (
                f"\n• *Alumnas:* Se cancelaron y reintegraron los créditos de {total_devueltas} reserva(s)."
                if total_devueltas > 0
                else "\n• *Alumnas:* No había alumnas inscriptas en esas clases."
            )
            return (
                f"✦ ¡Listo Deby! Cancelé y eliminé todas las clases del *{dia_nom} {fecha_display}* de la Agenda ✦\n\n"
                f"• *Turnos retirados ({len(horarios_cancelados)}):* {lista_hs}.{msg_alumnas}"
            )

        hora_clean = normalizar_hora_str(hora_str, fecha_str)
        h_i, m_i = map(int, hora_clean.split(':'))
        t_inicio = datetime.time(h_i, m_i)

        # Si Deby pidió borrar todas las clases de acá en adelante que coincidan con ese día y horario
        if cancelar_futuras_recurrentes:
            target_weekday = target_date.isoweekday()
            future_turnos = [
                t for t in Turno.objects.filter(fecha__gte=target_date, hora_inicio=t_inicio)
                if t.fecha.isoweekday() == target_weekday
            ]

            total_turnos = 0
            total_devueltas = 0
            for t in future_turnos:
                for r in t.reservas.filter(estado__in=['CONFIRMADA', 'PENDIENTE']):
                    r.estado = 'CANCELADA_TIEMPO'
                    r.save(update_fields=['estado'])
                    total_devueltas += 1
                    try:
                        registry.execute('reserva_cancelada_a_tiempo', r)
                    except Exception:
                        pass
                t.delete()
                total_turnos += 1

            # También dar de baja la plantilla del esquema para que no se autogeneren de nuevo
            plantillas = PlantillaTurno.objects.filter(dia_semana=target_weekday, hora_inicio=t_inicio)
            for p in plantillas:
                try:
                    registry.execute(
                        "after_slot_destroyed", 
                        {}, 
                        clase_id=p.clase_id, 
                        dia_semana=p.dia_semana, 
                        hora_inicio=p.hora_inicio
                    )
                except Exception:
                    pass
                p.delete()

            return (
                f"✦ ¡Listo Deby! Cancelé y eliminé todas las clases de los *{dia_nom}s a las {hora_clean} hs* de acá en adelante ✦\n\n"
                f"• *Agenda diaria:* Se eliminaron {total_turnos} clase(s) futuras (ya no figuran en la pantalla de Agenda).\n"
                f"• *Esquema semanal:* Se dio de baja el molde fijo para que no se sigan autogenerando turnos.\n"
                f"• *Alumnas:* Se cancelaron y devolvieron los créditos de {total_devueltas} reserva(s) registradas."
            )

        # Cancelación puntual de una única fecha
        turno = Turno.objects.filter(fecha=target_date, hora_inicio=t_inicio).first()
        if not turno:
            # Buscar coincidencia aproximada de hora
            turno = Turno.objects.filter(fecha=target_date, hora_inicio__hour=t_inicio.hour).first()

        if not turno:
            return f"✦ No encontré ninguna clase en la Agenda para el {dia_nom} {fecha_display} a las {hora_clean} hs."

        total_devueltas = 0
        for r in turno.reservas.filter(estado__in=['CONFIRMADA', 'PENDIENTE']):
            r.estado = 'CANCELADA_TIEMPO'
            r.save(update_fields=['estado'])
            total_devueltas += 1
            try:
                registry.execute('reserva_cancelada_a_tiempo', r)
            except Exception:
                pass

        # Eliminar el turno para que desaparezca de la Agenda del panel web
        turno.delete()

        msg_alumnas = f"\n• Se reintegraron los créditos de {total_devueltas} alumna(s) inscripta(s)." if total_devueltas > 0 else ""
        return (
            f"✦ ¡Listo Deby! Cancelé y eliminé la clase del *{dia_nom} {fecha_display} a las {hora_clean} hs* de la Agenda ✦\n\n"
            f"• La clase fue retirada de la Agenda diaria y ya no figurará activa en el panel web.{msg_alumnas}"
        )
    except Exception as e:
        logger.error(f"Error cancelando clase de agenda: {e}", exc_info=True)
        return f"✦ Ocurrió un error al cancelar la clase de la agenda: {e}"

@tool
def responder_propuesta_cancelacion_duena(decision: str, fecha_str: str = "", hora_str: str = "") -> str:
    """
    Usa esta herramienta cuando Deby responda a una consulta o propuesta del sistema sobre
    si cancelar o mantener una clase con bajo cupo (0 o 1 alumna) en las próximas 24hs.

    Parámetros:
    - decision: "CANCELAR" para dar de baja la clase, reintegrar a la alumna (si había) y avisar a la profesora.
                "MANTENER" para dejar la clase activa en la agenda tal como está.
    - fecha_str: (Opcional) Fecha de la clase si Deby la menciona (ej: 'hoy', 'mañana', 'viernes').
    - hora_str: (Opcional) Horario de la clase si Deby lo menciona (ej: '18hs', '10:00').
    """
    try:
        from core.models import Turno, Reserva
        from plugins.asistente.backend.models import RegistroAccionIA, ConversacionWhatsApp, MensajeWhatsAppLog
        from plugins.comunicaciones.backend.whatsapp_service import WhatsAppClient
        from backend_core.hooks import registry

        # 1. Buscar propuestas pendientes de respuesta de Deby
        propuestas = RegistroAccionIA.objects.filter(
            tipo_accion='PROPUESTA_CANCELACION_BAJO_CUPO',
            payload__resultado='PENDIENTE'
        ).order_by('-created_at')

        if not propuestas.exists():
            if decision.upper() in ['CANCELAR', 'BAJA', 'BORRAR', 'SI', 'SÍ'] and hora_str:
                return cancelar_o_eliminar_clase_agenda_duena(fecha_str=fecha_str or 'hoy', hora_str=hora_str)
            return (
                "✦ No encontré ninguna propuesta de cancelación pendiente para confirmar. "
                "Si querés cancelar o mantener una clase específica de la agenda, avisame el día y horario puntual."
            )

        propuesta_elegida = None
        if hora_str:
            hora_norm = hora_str.replace('hs', '').replace(':', '').strip()
            for p in propuestas:
                p_payload = p.payload or {}
                p_hora = p_payload.get('hora', '').replace(':', '').strip()
                if hora_norm in p_hora or p_hora in hora_norm:
                    propuesta_elegida = p
                    break
        
        if not propuesta_elegida:
            propuesta_elegida = propuestas.first()

        meta = propuesta_elegida.payload or {}
        turno_id = meta.get('turno_id')
        dia_nom = meta.get('dia_nom', 'Día')
        f_str = meta.get('fecha_str', meta.get('fecha', ''))
        h_str = meta.get('hora_str', meta.get('hora', ''))
        clase_nom = meta.get('clase_nombre', 'Pilates Reformer')
        prof_nom = meta.get('profesor_nombre', 'la profesora')
        prof_tel = meta.get('profesor_tel')
        inscriptas = meta.get('inscriptas', 0)
        alumna_nombre = meta.get('alumna_nombre')
        alumna_tel = meta.get('alumna_tel')

        client = WhatsAppClient()

        # CASO 1: DEBY DECIDE CANCELAR LA CLASE
        if decision.upper() in ['CANCELAR', 'BAJA', 'BORRAR', 'SI', 'SÍ']:
            turno = Turno.objects.filter(id=turno_id).first() if turno_id else None
            if turno and turno.estado != 'CANCELADO':
                turno.estado = 'CANCELADO'
                turno.save(update_fields=['estado'])

                if inscriptas >= 1:
                    reservas = turno.reservas.filter(estado='CONFIRMADA')
                    for r in reservas:
                        r.estado = 'CANCELADA_TIEMPO'
                        r.save(update_fields=['estado'])
                        alumna = r.usuario
                        if alumna:
                            try:
                                from plugins.membresias.backend.models import Suscripcion, ReservaMembresia
                                rm = ReservaMembresia.objects.filter(reserva=r).first()
                                if rm:
                                    sub = rm.suscripcion
                                    sub.clases_restantes += 1
                                    if sub.estado == 'AGOTADO':
                                        sub.estado = 'ACTIVO'
                                    sub.save()
                                    rm.delete()
                                else:
                                    sub = Suscripcion.objects.filter(
                                        usuario=alumna,
                                        estado__in=['ACTIVO', 'AGOTADO']
                                    ).order_by('-fecha_inicio').first()
                                    if sub:
                                        sub.clases_restantes += 1
                                        if sub.estado == 'AGOTADO':
                                            sub.estado = 'ACTIVO'
                                        sub.save()
                            except Exception as e:
                                logger.error(f"Error reintegrando credito a alumna: {e}")

                        tel_alumna_clean = alumna_tel.replace('+', '').replace(' ', '').replace('-', '') if alumna_tel else ''
                        if tel_alumna_clean and len(tel_alumna_clean) >= 8:
                            msg_alumna = (
                                f"¡Hola {alumna_nombre or 'hermosa'}! ✦ Te escribimos desde Violett Pilates.\n\n"
                                f"Te contamos que para el turno de {clase_nom} del {dia_nom} {f_str} a las {h_str} hs "
                                f"no se alcanzó el cupo mínimo requerido (mínimo 2 alumnas).\n\n"
                                f"La clase fue cancelada y tu crédito ya fue reintegrado automáticamente a tu abono ✦. "
                                f"Tenés tu clase disponible para reprogramar en el horario que prefieras ✨."
                            )
                            client.send_text_message(tel_alumna_clean, msg_alumna)

                if prof_tel:
                    clean_prof_tel = str(prof_tel).replace('+', '').replace(' ', '').replace('-', '')
                    msg_prof = (
                        f"¡Hola {prof_nom}! ✦ Te avisamos que el turno de {clase_nom} del {dia_nom} {f_str} "
                        f"a las {h_str} hs fue cancelado por baja inscripción. ¡Que tengas lindo día!"
                    )
                    client.send_text_message(clean_prof_tel, msg_prof)

            if not isinstance(propuesta_elegida.payload, dict):
                propuesta_elegida.payload = {}
            propuesta_elegida.payload['resultado'] = 'CONFIRMADA'
            propuesta_elegida.save(update_fields=['payload'])

            detalle_alumna_res = f"\n• Le reintegramos el crédito a *{alumna_nombre}* y le enviamos el aviso por WhatsApp." if inscriptas >= 1 else "\n• La clase estaba sin alumnas."
            return (
                f"✦ ¡Listo Deby! Confirmé la cancelación de la clase de *{clase_nom}* del *{dia_nom} {f_str} a las {h_str} hs* ✦\n"
                f"{detalle_alumna_res}\n"
                f"• Le avisamos a la profe {prof_nom} para que no viaje al estudio."
            )

        # CASO 2: DEBY DECIDE MANTENER LA CLASE
        else:
            if not isinstance(propuesta_elegida.payload, dict):
                propuesta_elegida.payload = {}
            propuesta_elegida.payload['resultado'] = 'RECHAZADA'
            propuesta_elegida.save(update_fields=['payload'])
            return (
                f"✦ ¡Perfecto Deby! La clase de *{clase_nom}* del *{dia_nom} {f_str} a las {h_str} hs* "
                f"queda *MANTENIDA* y activa en la grilla. No se cancelará ✨."
            )
    except Exception as e:
        logger.error(f"Error procesando respuesta de cancelacion de Deby: {e}", exc_info=True)
        return f"✦ Ocurrió un error al procesar tu decisión: {e}"


@tool
def corregir_asistencia_retroactiva_duena(
    nombre_o_tel_alumna: str,
    fecha_o_dia: str,
    hora_str: str = "",
    nuevo_estado: str = "ASISTIO",
    motivo: str = "Corrección manual informada por Débora por WhatsApp"
) -> str:
    """
    Comando para la dueña (Deby): Corrige o registra retroactivamente la asistencia de una alumna a una clase pasada
    (por ejemplo, si se canceló por error una clase que sí se dio, o no se anotó a una alumna que vino a clase).
    Anota que la alumna asistió (o el estado solicitado), descuenta automáticamente el crédito correspondiente de su plan
    para mantener las cuentas al día, marca la clase como Modificada y guarda el log de auditoría con la justificación.

    Parámetros:
      - nombre_o_tel_alumna: Nombre o teléfono de la alumna (ej: 'Luz Dobias', 'Luz', '1167437391').
      - fecha_o_dia: Fecha de la clase (ej: 'ayer', 'el viernes pasado', '11 de noviembre', '11/11', '2026-11-11').
      - hora_str: Hora de la clase (ej: '19:00', '19', '18:00', '7 de la tarde'). Si se omite, buscará la clase de ese día.
      - nuevo_estado: 'ASISTIO' (o 'TOMADA') por defecto. También permite 'CANCELADA', 'AUSENTE', 'CONFIRMADA'.
      - motivo: Motivo o explicación del cambio (ej: 'Se canceló sin querer pero la alumna vino a clase').
    """
    alumna, matches, err = buscar_alumna_flexible(nombre_o_tel_alumna)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(
            nombre_o_tel_alumna,
            matches,
            f"corregir o registrar su asistencia para el {fecha_o_dia}"
        )
    elif not alumna:
        return f"✦ No encontré a ninguna alumna registrada con '{nombre_o_tel_alumna}' en la base de datos."

    registrar_alumna_activa(alumna)

    # Interpretar fecha con soporte para pasado
    today = timezone.localdate()
    s_fecha = fecha_o_dia.strip().lower()

    target_date = None
    if s_fecha in ['hoy', 'today']:
        target_date = today
    elif s_fecha in ['ayer', 'yesterday']:
        target_date = today - datetime.timedelta(days=1)
    elif s_fecha in ['anteayer', 'ante ayer']:
        target_date = today - datetime.timedelta(days=2)
    else:
        # Detectar "pasado" ej: "el viernes pasado"
        dias_semana = {
            'lunes': 0, 'lun': 0,
            'martes': 1, 'mar': 1,
            'miercoles': 2, 'miércoles': 2, 'mie': 2, 'mié': 2,
            'jueves': 3, 'jue': 3,
            'viernes': 4, 'vie': 4,
            'sabado': 5, 'sábado': 5, 'sab': 5, 'sáb': 5,
            'domingo': 6, 'dom': 6,
        }
        for dia_nom, dia_idx in dias_semana.items():
            if dia_nom in s_fecha:
                dias_atras = (today.weekday() - dia_idx) % 7
                if dias_atras == 0 and ('pasado' in s_fecha or 'anterior' in s_fecha):
                    dias_atras = 7
                elif 'pasado' in s_fecha or 'anterior' in s_fecha:
                    if dias_atras == 0:
                        dias_atras = 7
                target_date = today - datetime.timedelta(days=dias_atras)
                break
        
        if not target_date:
            try:
                target_date = resolver_fecha(fecha_o_dia)
            except Exception:
                target_date = today

    # Resolver hora
    hora_clean = ""
    if hora_str:
        hora_clean = normalizar_hora_str(hora_str)

    # Mapear estado
    st = nuevo_estado.upper().strip()
    if any(k in st for k in ['ASIST', 'TOMADA', 'VINO', 'PRESENTE', 'SI VINO', 'SÍ VINO']):
        estado_code = 'TOMADA'
        estado_label = 'Asistió'
    elif any(k in st for k in ['AUSENTE', 'FALTO', 'FALTÓ', 'NO VINO']):
        estado_code = 'AUSENTE'
        estado_label = 'Ausente'
    elif any(k in st for k in ['CANCEL', 'DEVUELVE', 'DEVOLVER']):
        estado_code = 'CANCELADA_TIEMPO'
        estado_label = 'Cancelada (Crédito devuelto)'
    elif any(k in st for k in ['PENDIENTE', 'FUTURA', 'CONFIRMADA']):
        estado_code = 'CONFIRMADA'
        estado_label = 'Pendiente / Confirmada'
    else:
        estado_code = 'TOMADA'
        estado_label = 'Asistió'

    # Ejecutar la corrección en el servicio central
    from core.services import corregir_o_registrar_asistencia_retroactiva
    motivo_final = motivo or f"Corrección manual de Débora por WhatsApp ({estado_label})"

    ok, msg, res_obj = corregir_o_registrar_asistencia_retroactiva(
        usuario=alumna,
        fecha=target_date,
        hora_inicio=hora_clean if hora_clean else None,
        nuevo_estado=estado_code,
        realizado_por="Débora (WhatsApp)",
        motivo=motivo_final,
        ajustar_credito=True
    )

    if not ok:
        return f"✦ No pude registrar la corrección: {msg}"

    # Consultar estado del abono post-ajuste para devolver reporte detallado
    from plugins.membresias.backend.models import Suscripcion
    sub = Suscripcion.objects.filter(usuario=alumna, estado__in=['ACTIVO', 'AGOTADO']).order_by('-fecha_inicio').first()
    
    dias_es = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
    dia_nombre = dias_es[target_date.weekday()]
    hora_mostrada = res_obj.turno.hora_inicio.strftime('%H:%M') if res_obj and res_obj.turno else (hora_clean or "19:00")

    detalles_plan = ""
    if sub:
        detalles_plan = f"\n• Plan: **{sub.plan.nombre}**\n• Clases restantes libres en su abono: **{sub.clases_restantes}**"
    
    return (
        f"✦ **¡Listo Deby! Corregí la asistencia de {alumna.nombre} {alumna.apellido}.**\n\n"
        f"• Clase: **{dia_nombre} {target_date.strftime('%d/%m/%Y')}** a las **{hora_mostrada} hs**\n"
        f"• Estado actualizado: **{estado_label}**\n"
        f"• Marca: ✦ **Modificada manualmente** (con badge en el panel web)\n"
        f"• Auditoría: Quedó registrado en los logs del sistema con motivo: *\"{motivo_final}\"* {detalles_plan}\n\n"
        f"El balance de clases y créditos de {alumna.nombre} ya quedó perfectamente sincronizado."
    )


@tool
def confirmar_sincronizacion_ficha_duena(decision: str = "CONFIRMAR", correcciones: str = "") -> str:
    """
    Comando para la dueña (Deby): Confirma o descarta la sincronización en la base de datos de una ficha física de alumna previamente escaneada por WhatsApp.
    Impacta cada clase en el historial de la alumna (como TOMADA o AUSENTE con el badge de Modificada) y reconcilia sus créditos.

    Parámetros:
    - decision: 'CONFIRMAR' para guardar definitivamente las clases en la base de datos, o 'CANCELAR' para descartar.
    - correcciones: Opcional, si Deby indicó cambiar alguna fecha o detalle.
    """
    conversacion = get_conversacion_activa()
    if not conversacion or not getattr(conversacion, 'metadata', None) or not conversacion.metadata.get('propuesta_ficha_alumna'):
        from ..models import ConversacionWhatsApp
        from ..config_loader import get_asistente_config, obtener_todos_telefonos_staff
        telefonos_staff = obtener_todos_telefonos_staff()
        conv_cands = ConversacionWhatsApp.objects.filter(telefono__in=telefonos_staff).exclude(metadata={}).order_by('-updated_at')
        for c in conv_cands:
            if c.metadata.get('propuesta_ficha_alumna'):
                conversacion = c
                break
        if not conversacion or not conversacion.metadata.get('propuesta_ficha_alumna'):
            conv_duena = ConversacionWhatsApp.objects.filter(rol_detectado='DUENA').exclude(metadata={}).order_by('-updated_at').first()
            if conv_duena and conv_duena.metadata.get('propuesta_ficha_alumna'):
                conversacion = conv_duena

    if not conversacion or not conversacion.metadata.get('propuesta_ficha_alumna'):
        return "✦ No tengo ninguna propuesta de ficha física pendiente de confirmación en este momento. Si enviaste una foto recién, aguardá unos segundos o volvé a enviarla."

    decision_norm = decision.strip().upper()
    if any(k in decision_norm for k in ['CANCEL', 'NO', 'DESCART']):
        conversacion.metadata.pop('propuesta_ficha_alumna', None)
        conversacion.save(update_fields=['metadata'])
        return "✦ Descarté la propuesta de la ficha. No se realizó ningún cambio en el historial de clases."

    propuesta = conversacion.metadata.pop('propuesta_ficha_alumna')
    conversacion.save(update_fields=['metadata'])

    usuario_id = propuesta.get('usuario_id')
    ciclos = propuesta.get('ciclos', [])

    try:
        usuario = Usuario.objects.get(id=usuario_id)
    except Usuario.DoesNotExist:
        return "✦ No pude encontrar al usuario en la base de datos para asociar las clases."

    from core.services import sincronizar_clases_desde_ficha
    ok, msg, total = sincronizar_clases_desde_ficha(usuario=usuario, ciclos_o_clases=ciclos, realizado_por="Débora (WhatsApp Ficha)")

    if not ok:
        return f"✦ Hubo un error al sincronizar las clases: {msg}"

    from plugins.membresias.backend.models import Suscripcion
    sub = Suscripcion.objects.filter(usuario=usuario, estado__in=['ACTIVO', 'AGOTADO']).order_by('-fecha_inicio').first()

    info_abono = ""
    if sub:
        info_abono = f"\n• Abono activo: **{sub.plan.nombre}**\n• Clases libres restantes: **{sub.clases_restantes}** (Estado: {sub.estado})"

    return (
        f"✅ **¡Excelente Deby! Sincronicé las {total} clases de la ficha física de {usuario.nombre} {usuario.apellido} en el sistema.**\n\n"
        f"• Se actualizaron sus asistencias y fechas en la base de datos.\n"
        f"• Cada clase quedó identificada con el badge ✦ **Modificada** y guardada en el historial de auditoría.{info_abono}\n\n"
        f"El historial de {usuario.nombre} ya quedó 100% al día con su ficha en papel."
    )


@tool
def derivar_a_atencion_humana(motivo: str = "Solicitud de atención con una persona") -> str:
    """
    Deriva la conversación actual al equipo de atención humana y administración del estudio.
    Úsala OBLIGATORIAMENTE cuando la alumna, cliente o persona pida hablar con una persona de carne y hueso,
    con la dueña (Deby), con una recepcionista, cuando exprese un reclamo, queja, disconformidad,
    o una situación especial que requiera atención humana directa.
    Pausa automáticamente a la IA en este chat y avisa de inmediato al staff por WhatsApp.
    """
    try:
        from plugins.comunicaciones.backend.whatsapp_service import WhatsAppClient, obtener_telefonos_staff_alertas, _registrar_log_saliente
        from plugins.asistente.backend.models import RegistroAccionIA

        conv = get_conversacion_activa()
        if not conv:
            return (
                "¡Por supuesto! ✦ Ya le avisé al equipo de recepción y a la administración del estudio "
                "para que una persona se ponga en contacto con vos a la brevedad 🌸."
            )

        # Pausar la conversación para atención humana (no responderá más automáticamente)
        conv.estado = 'ESPERANDO_HUMANO'
        conv.save(update_fields=['estado', 'updated_at'])

        # Datos del contacto
        usuario = conv.usuario
        nombre = f"{usuario.nombre} {usuario.apellido}".strip() if usuario and hasattr(usuario, 'nombre') else "Contacto"
        phone = conv.telefono
        rol = conv.rol_detectado

        # Avisar inmediatamente al staff y a Débora por WhatsApp
        msg_staff = (
            f"✦ *Aviso Staff — Solicitud de Atención Humana* ✦\n\n"
            f"• *Contacto:* {nombre} ({phone})\n"
            f"• *Rol:* {rol}\n"
            f"• *Motivo:* \"{motivo}\"\n\n"
            f"⏸️ *Acción:* La IA fue pausada automáticamente en este chat. Podés responderle directamente por WhatsApp o desde el panel web."
        )

        client = WhatsAppClient()
        telefonos_staff = obtener_telefonos_staff_alertas()
        for t_dest in telefonos_staff:
            clean_dest = str(t_dest).replace('+', '').replace('-', '').replace(' ', '')
            clean_user = str(phone).replace('+', '').replace('-', '').replace(' ', '')
            if clean_dest == clean_user or clean_dest.endswith(clean_user[-8:]):
                continue
            try:
                client.send_text_message(t_dest, msg_staff)
                _registrar_log_saliente(t_dest, None, msg_staff, "aviso_staff_atencion_humana")
            except Exception as e_send:
                logger.warning(f"Error enviando aviso de atención humana a staff {t_dest}: {e_send}")

        RegistroAccionIA.objects.create(
            conversacion=conv,
            tipo_accion='OFERTA_PROACTIVA',
            descripcion=f"Conversación pausada y derivada a atención humana para {nombre} ({phone}). Motivo: {motivo}",
            payload={'derivado_a_humano': True, 'motivo': motivo, 'telefono': phone}
        )

        nombre_pila = nombre.split()[0] if nombre and nombre != "Contacto" else ""
        nombre_saludo = f" {nombre_pila}" if nombre_pila else ""

        return (
            f"¡Por supuesto{nombre_saludo}! ✦ Ya le avisé al equipo de recepción y a la administración del estudio "
            f"para que una persona se comunique con vos por este mismo chat a la brevedad 🌸.\n\n"
            f"Pausé mis respuestas automáticas por acá para que puedan conversar tranquilamente. ¡Muchas gracias por tu paciencia! ✨"
        )
    except Exception as e:
        logger.error(f"Error en derivar_a_atencion_humana: {e}", exc_info=True)
        return (
            "¡Por supuesto! ✦ Ya le avisé al equipo del estudio para que una persona se comunique con vos a la brevedad 🌸.\n\n"
            "Pausé mis respuestas automáticas por acá para que puedan conversar directamente."
        )


@tool
def reactivar_ia_conversacion_duena(nombre_o_tel_contacto: str) -> str:
    """
    Comando para la dueña (Deby): reactiva las respuestas automáticas de la IA en una conversación que estaba pausada en 'ESPERANDO_HUMANO'.
    (ej: 'reactivá la IA para Luz', 'reanudá el bot para 1162051543', 'activá de nuevo el bot en el chat de Marcela').
    """
    try:
        from plugins.asistente.backend.models import ConversacionWhatsApp

        nom_clean = nombre_o_tel_contacto.strip().lower()
        conv = None

        # 1. Buscar por teléfono si hay dígitos
        digits = re.sub(r'\D', '', nom_clean)
        if len(digits) >= 8:
            conv = ConversacionWhatsApp.objects.filter(telefono__icontains=digits[-8:]).first()

        # 2. Buscar por nombre de usuario asociado
        if not conv:
            conv = ConversacionWhatsApp.objects.filter(
                usuario__nombre__icontains=nom_clean
            ).first() or ConversacionWhatsApp.objects.filter(
                usuario__apellido__icontains=nom_clean
            ).first()

        if not conv:
            return f"✦ No encontré ninguna conversación registrada para '{nombre_o_tel_contacto}'."

        conv.estado = 'ACTIVO'
        conv.save(update_fields=['estado', 'updated_at'])

        nombre_mostrar = f"{conv.usuario.nombre} {conv.usuario.apellido}".strip() if conv.usuario and hasattr(conv.usuario, 'nombre') else conv.telefono
        return f"✦ ¡Listo Deby! Reactivé las respuestas automáticas de la IA para *{nombre_mostrar}* ({conv.telefono}) ✨."
    except Exception as e:
        return f"✦ Error reactivando la IA: {e}"


@tool
def corregir_asistencia_alumna_duena(nombre_o_tel_alumna: str, fecha_o_dia: str, hora_str: str, nuevo_estado: str = "PRESENTE", motivo: str = "Corrección manual de la dueña") -> str:
    """
    Comando para la dueña (Deby): corrige o cambia la asistencia de una alumna en una clase específica
    (ej: si la profesora la marcó ausente por error y sí vino, o si figuraba presente y no vino).

    Parámetros:
    - nombre_o_tel_alumna: Nombre, apellido o teléfono de la alumna (ej: 'Luz Dobias', 'Norma Staino').
    - fecha_o_dia: 'hoy', 'ayer' o día/fecha de la clase (ej: '20/11/2026', 'viernes').
    - hora_str: Hora de la clase (ej: '19:00', '18', '19').
    - nuevo_estado: 'PRESENTE' (o 'TOMADA') para marcar asistencia, o 'AUSENTE' para marcar inasistencia.
    - motivo: Razón de la corrección (opcional).
    """
    alumna, matches, err = buscar_alumna_flexible(nombre_o_tel_alumna)
    if err == "multiples":
        return formatear_opciones_human_in_the_loop(nombre_o_tel_alumna, matches, f"corregir su asistencia a {nuevo_estado}")
    elif not alumna:
        return f"✦ No encontré a ninguna alumna registrada como '{nombre_o_tel_alumna}' en Violett Pilates."

    target_date = resolver_fecha(fecha_o_dia)
    hora_clean = normalizar_hora_str(hora_str, fecha_o_dia)

    try:
        from core.models import Turno, Reserva
        from core.services import registrar_log_movimiento

        turnos = Turno.objects.filter(
            fecha=target_date,
            hora_inicio__startswith=hora_clean[:2]
        ).select_related('clase')

        if not turnos.exists():
            return f"✦ No encontré una clase programada para el {target_date.strftime('%d/%m/%Y')} a las {hora_clean} hs."

        turno = turnos.first()
        reserva = Reserva.objects.filter(turno=turno, usuario=alumna).first()
        if not reserva:
            reserva = Reserva.objects.filter(turno=turno, nombre_temporal__icontains=alumna.nombre).first()

        if not reserva:
            return f"✦ {alumna.nombre} {alumna.apellido} no tiene una reserva registrada en la clase del {target_date.strftime('%d/%m/%Y')} a las {hora_clean} hs."

        estado_anterior = reserva.estado
        es_presente = any(k in nuevo_estado.lower() for k in ['presente', 'tomada', 'vino', 'asistio', 'asistió'])
        nuevo_val = 'TOMADA' if es_presente else 'AUSENTE'

        if estado_anterior == nuevo_val:
            return f"✦ La reserva de {alumna.nombre} ya figura con estado *{nuevo_val}* en esa clase."

        reserva.estado = nuevo_val
        reserva.modificada_manualmente = True
        reserva.motivo_modificacion = motivo
        reserva.modificada_por = 'Débora (WhatsApp)'
        reserva.fecha_modificacion = timezone.now()
        reserva.save(update_fields=['estado', 'modificada_manualmente', 'motivo_modificacion', 'modificada_por', 'fecha_modificacion'])

        registrar_log_movimiento(
            usuario=alumna,
            turno=turno,
            tipo_movimiento='ESTADO_CAMBIADO',
            reserva=reserva,
            estado_anterior=estado_anterior,
            estado_nuevo=nuevo_val,
            realizado_por='Débora (WhatsApp)',
            motivo=motivo
        )

        nombre_comp = f"{alumna.nombre} {alumna.apellido}".strip()
        dias_es = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
        dia_nom = dias_es[target_date.weekday()]
        estado_label = "PRESENTE (Clase Tomada)" if nuevo_val == 'TOMADA' else "AUSENTE"

        return f"✦ ¡Listo Deby! Corregí la asistencia de *{nombre_comp}* para la clase del *{dia_nom} {target_date.strftime('%d/%m')} a las {hora_clean} hs*:\n• Estado anterior: {estado_anterior}\n• Estado actualizado: *{estado_label}*\n• Motivo asentado: {motivo} ✨."
    except Exception as e:
        return f"✦ Error al corregir asistencia: {e}"

