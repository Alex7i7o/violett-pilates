# Developed by FireSeed - Fueling Innovation
import datetime
from django.core.management.base import BaseCommand
from django.utils import timezone
from backend_core.plugin_loader import get_plugin_config
from plugins.estetica_agenda.backend.models import ReservaEstetica
from plugins.estetica_agenda.backend.notifications import (
    _send_whatsapp_text_or_template,
    _send_estetica_push,
)


class Command(BaseCommand):
    help = "Envía recordatorios diarios (09:00 AM) para los turnos confirmados de mañana en Violett Estética."

    def handle(self, *args, **options):
        manana = timezone.localdate() + datetime.timedelta(days=1)
        est_cfg = get_plugin_config('estetica') or {}
        direccion = est_cfg.get('direccion', 'Comisionado Indart 2822, San Justo')

        reservas = ReservaEstetica.objects.select_related('usuario', 'servicio').filter(
            fecha=manana,
            estado='CONFIRMADA',
        )
        enviados = 0
        for r in reservas:
            nombre = r.usuario.nombre or r.usuario.email
            hora_str = r.hora_inicio.strftime('%H:%M')
            fecha_str = r.fecha.strftime('%d/%m/%Y')
            servicio = r.servicio.nombre

            components = [{
                "type": "body",
                "parameters": [
                    {"type": "text", "text": nombre},
                    {"type": "text", "text": servicio},
                    {"type": "text", "text": hora_str},
                ]
            }]
            fallback = (
                f"✦ ¡Hola {nombre}! Te recordamos que mañana {fecha_str} a las *{hora_str} hs* "
                f"tenés tu turno de *{servicio}* en Violett Estética.\n📍 {direccion}"
            )
            _send_whatsapp_text_or_template(r.usuario, "recordatorio_turno_estetica", components, fallback)
            _send_estetica_push(
                r.usuario,
                "Recordatorio de Turno — Mañana",
                f"Te esperamos mañana a las {hora_str} hs para {servicio}.",
                url='/mi-cuenta',
            )
            enviados += 1

        self.stdout.write(self.style.SUCCESS(f"[ESTETICA CRON] Recordatorios procesados para {manana}: {enviados}"))
