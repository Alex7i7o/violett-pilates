# Developed by FireSeed - Fueling Innovation
import logging
import threading
from django.conf import settings
from backend_core.plugin_loader import get_plugin_config

logger = logging.getLogger(__name__)


def _get_estetica_app_url() -> str:
    return getattr(settings, 'FRONTEND_URL', 'https://violett.com.ar/estetica/app').rstrip('/')


def _send_whatsapp_text_or_template(usuario, template_name: str, components: list, fallback_text: str):
    telefono = getattr(usuario, 'telefono', None)
    if not telefono:
        return
    try:
        from plugins.comunicaciones.backend.whatsapp_service import WhatsAppClient
        client = WhatsAppClient()
        sent = False
        if template_name:
            sent = client._send_template(telefono, template_name, components)
        if not sent and hasattr(client, 'send_free_text'):
            client.send_free_text(telefono, fallback_text)
    except Exception as e:
        logger.warning(f"[ESTETICA WHATSAPP] No se pudo enviar notificación a {telefono}: {e}")


def _send_estetica_email(subject: str, template_name: str, context: dict, recipient_email: str):
    if not recipient_email:
        return
    try:
        from plugins.comunicaciones.backend.email_service import send_transactional_email
        send_transactional_email(
            subject=subject,
            template_name=template_name,
            context=context,
            recipient_list=[recipient_email],
        )
    except Exception as e:
        logger.warning(f"[ESTETICA EMAIL] No se pudo enviar email '{subject}' a {recipient_email}: {e}")


def _send_estetica_push(usuario, title: str, body: str, url: str = '/mi-cuenta'):
    try:
        from plugins.webpush.backend.services import send_webpush
        send_webpush(usuario, title, body, data={'url': url})
    except Exception as e:
        logger.debug(f"[ESTETICA WEBPUSH] Push omitido: {e}")


def notificar_reserva_estetica_creada(usuario, reserva):
    """Dispara Email, WhatsApp y WebPush en background al confirmar un turno de Estética."""
    est_cfg = get_plugin_config('estetica')
    direccion = est_cfg.get('direccion', 'Comisionado Indart 2822, San Justo')
    fecha_str = reserva.fecha.strftime('%d/%m/%Y')
    hora_str = reserva.hora_inicio.strftime('%H:%M')
    servicio_nombre = reserva.servicio.nombre
    nombre = usuario.nombre or usuario.email
    app_url = _get_estetica_app_url()

    def _run():
        components = [{
            "type": "body",
            "parameters": [
                {"type": "text", "text": nombre},
                {"type": "text", "text": servicio_nombre},
                {"type": "text", "text": f"{fecha_str} a las {hora_str} hs"},
            ]
        }]
        fallback = (
            f"✦ ¡Hola {nombre}! Tu turno de *{servicio_nombre}* en Violett Estética quedó confirmado "
            f"para el *{fecha_str}* a las *{hora_str} hs*.\n📍 {direccion}"
        )
        _send_whatsapp_text_or_template(usuario, "reserva_confirmada_estetica", components, fallback)

        _send_estetica_email(
            subject='¡Turno Confirmado! — Violett Estética',
            template_name='emails/booking_confirmation.html',
            context={
                'nombre': nombre,
                'clase_nombre': servicio_nombre,
                'servicio_nombre': servicio_nombre,
                'duracion_minutos': reserva.servicio.duracion_minutos,
                'fecha': fecha_str,
                'hora': hora_str,
                'profesor': 'Equipo Violett Estética',
                'direccion': direccion,
                'app_url': app_url,
            },
            recipient_email=usuario.email,
        )

        _send_estetica_push(
            usuario,
            "Turno Confirmado — Violett Estética",
            f"Te esperamos el {fecha_str} a las {hora_str} hs para {servicio_nombre}.",
            url='/mi-cuenta',
        )

    threading.Thread(target=_run, daemon=True).start()


def notificar_reserva_estetica_reprogramada(usuario, reserva):
    """Dispara Email, WhatsApp y WebPush en background al reprogramar un turno de Estética."""
    est_cfg = get_plugin_config('estetica')
    direccion = est_cfg.get('direccion', 'Comisionado Indart 2822, San Justo')
    fecha_str = reserva.fecha.strftime('%d/%m/%Y')
    hora_str = reserva.hora_inicio.strftime('%H:%M')
    servicio_nombre = reserva.servicio.nombre
    nombre = usuario.nombre or usuario.email
    app_url = _get_estetica_app_url()

    def _run():
        fallback = (
            f"✦ ¡Hola {nombre}! Tu turno de *{servicio_nombre}* en Violett Estética fue reprogramado "
            f"para el *{fecha_str}* a las *{hora_str} hs*.\n📍 {direccion}"
        )
        _send_whatsapp_text_or_template(usuario, "", [], fallback)

        _send_estetica_email(
            subject='Turno Reprogramado — Violett Estética',
            template_name='emails/booking_confirmation.html',
            context={
                'nombre': nombre,
                'clase_nombre': servicio_nombre,
                'servicio_nombre': servicio_nombre,
                'duracion_minutos': reserva.servicio.duracion_minutos,
                'fecha': fecha_str,
                'hora': hora_str,
                'profesor': 'Equipo Violett Estética',
                'direccion': direccion,
                'app_url': app_url,
            },
            recipient_email=usuario.email,
        )

        _send_estetica_push(
            usuario,
            "Turno Reprogramado",
            f"Tu sesión de {servicio_nombre} pasó al {fecha_str} a las {hora_str} hs.",
            url='/mi-cuenta',
        )

    threading.Thread(target=_run, daemon=True).start()


def notificar_reserva_estetica_cancelada(usuario, reserva, credito_devuelto: bool = False):
    """Dispara Email, WhatsApp y WebPush en background al cancelar un turno de Estética."""
    fecha_str = reserva.fecha.strftime('%d/%m/%Y')
    hora_str = reserva.hora_inicio.strftime('%H:%M')
    servicio_nombre = reserva.servicio.nombre
    nombre = usuario.nombre or usuario.email
    app_url = _get_estetica_app_url()

    def _run():
        nota_credito = " Se reintegró 1 sesión a tu billetera." if credito_devuelto else ""
        fallback = (
            f"✦ Hola {nombre}, te confirmamos la cancelación de tu turno de *{servicio_nombre}* "
            f"del {fecha_str} a las {hora_str} hs.{nota_credito}"
        )
        _send_whatsapp_text_or_template(usuario, "", [], fallback)

        _send_estetica_email(
            subject='Turno Cancelado — Violett Estética',
            template_name='emails/booking_cancellation.html',
            context={
                'nombre': nombre,
                'clase_nombre': servicio_nombre,
                'servicio_nombre': servicio_nombre,
                'fecha': fecha_str,
                'hora': hora_str,
                'credito_devuelto': credito_devuelto,
                'app_url': app_url,
            },
            recipient_email=usuario.email,
        )

        _send_estetica_push(
            usuario,
            "Turno Cancelado",
            f"Se canceló tu turno de {servicio_nombre} del {fecha_str}.{nota_credito}",
            url='/mi-cuenta',
        )

    threading.Thread(target=_run, daemon=True).start()


def notificar_billetera_acreditada(usuario, billetera):
    """Envía email y push cuando se acredita un nuevo paquete de sesiones."""
    nombre = usuario.nombre or usuario.email
    servicio_nombre = billetera.servicio.nombre
    venc_str = billetera.fecha_vencimiento.strftime('%d/%m/%Y') if billetera.fecha_vencimiento else '-'
    app_url = _get_estetica_app_url()

    def _run():
        _send_estetica_email(
            subject='¡Nuevo Paquete Activo! — Violett Estética',
            template_name='emails/plan_assigned.html',
            context={
                'nombre': nombre,
                'plan_nombre': f"Paquete {servicio_nombre}",
                'clases_restantes': billetera.sesiones_restantes,
                'fecha_vencimiento': venc_str,
                'app_url': app_url,
            },
            recipient_email=usuario.email,
        )
        _send_estetica_push(
            usuario,
            "¡Paquete Acreditado!",
            f"Ya tenés {billetera.sesiones_restantes} sesión(es) de {servicio_nombre} disponibles hasta el {venc_str}.",
            url='/mi-cuenta',
        )

    threading.Thread(target=_run, daemon=True).start()
