# Developed by FireSeed - Fueling Innovation
import logging
from django.utils.dateparse import parse_date, parse_time
from backend_core.hooks import registry

logger = logging.getLogger(__name__)


def on_pago_servicio_turno_confirmado(context, **kwargs):
    """
    Hook invocado por MercadoPagoWebhookView cuando una paciente abona una sesión individual
    directamente desde el paso de confirmación del BookingFunnel.
    """
    usuario = kwargs.get('usuario')
    servicio = kwargs.get('servicio')
    fecha_str = kwargs.get('fecha_str')
    hora_str = kwargs.get('hora_str')

    if not usuario or not servicio or not fecha_str or not hora_str:
        return context

    from .models import ReservaEstetica
    from .views import calcular_hora_fin, verificar_solapamiento
    from .google_calendar_service import crear_evento_calendario
    from .notifications import notificar_reserva_estetica_creada

    fecha = parse_date(str(fecha_str))
    if len(str(hora_str)) == 5:
        hora_str = f"{hora_str}:00"
    hora_inicio = parse_time(str(hora_str))
    if not fecha or not hora_inicio:
        return context

    hora_fin = calcular_hora_fin(fecha, hora_inicio, servicio.duracion_minutos)

    # Evitar duplicados si MP reenvía el mismo webhook
    if ReservaEstetica.objects.filter(
        usuario=usuario,
        servicio=servicio,
        fecha=fecha,
        hora_inicio=hora_inicio,
        estado='CONFIRMADA',
    ).exists():
        return context

    if verificar_solapamiento(fecha, hora_inicio, hora_fin):
        # Si el slot se ocupó mientras pagaba, acreditamos 1 sesión en su billetera para que elija otro horario
        logger.warning(f"[ESTETICA MP] Slot ocupado tras pago para {usuario.email}; acreditando 1 sesión en billetera.")
        registry.execute(
            'pago_servicio_regla_confirmado',
            {},
            usuario=usuario,
            servicio=servicio,
            regla=None,
            sesiones_directas=1,
        )
        return context

    reserva = ReservaEstetica.objects.create(
        usuario=usuario,
        servicio=servicio,
        fecha=fecha,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
        estado='CONFIRMADA',
    )

    try:
        event_id = crear_evento_calendario(reserva)
        if event_id:
            reserva.google_event_id = event_id
            reserva.save(update_fields=['google_event_id'])
    except Exception as e:
        logger.error(f"[GOOGLE CALENDAR] Error creando evento tras pago MP: {e}")

    try:
        notificar_reserva_estetica_creada(usuario, reserva)
    except Exception as e:
        logger.error(f"[NOTIFICACIONES ESTETICA] Error notificando turno MP: {e}")

    return context


registry.register('pago_servicio_turno_confirmado', on_pago_servicio_turno_confirmado)
