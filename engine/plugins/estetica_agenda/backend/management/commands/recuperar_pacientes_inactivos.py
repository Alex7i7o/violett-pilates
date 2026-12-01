# Developed by FireSeed - Fueling Innovation
import datetime
from django.core.management.base import BaseCommand
from django.db.models import Max
from django.utils import timezone
from core.models import Usuario
from plugins.estetica_agenda.backend.models import ReservaEstetica
from plugins.estetica_agenda.backend.notifications import _send_whatsapp_text_or_template


class Command(BaseCommand):
    help = "Detecta pacientes de Estética sin visitas en los últimos 30 días y sin turnos futuros, enviando un mensaje de recuperación."

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Solo muestra candidatos sin enviar mensajes.')

    def handle(self, *args, **options):
        hoy = timezone.localdate()
        hace_30_dias = hoy - datetime.timedelta(days=30)
        dry_run = options.get('dry_run', False)

        # Pacientes con al menos un turno pasado y sin turnos confirmados a futuro
        con_futuro = set(
            ReservaEstetica.objects.filter(fecha__gte=hoy, estado='CONFIRMADA').values_list('usuario_id', flat=True)
        )
        ultimas_visitas = (
            ReservaEstetica.objects.filter(estado__in=['ASISTIO', 'CONFIRMADA'], fecha__lt=hoy)
            .values('usuario_id')
            .annotate(ultima_fecha=Max('fecha'))
            .filter(ultima_fecha__lt=hace_30_dias)
        )

        candidatos = [row for row in ultimas_visitas if row['usuario_id'] not in con_futuro]
        enviados = 0

        for row in candidatos:
            usuario = Usuario.objects.filter(id=row['usuario_id'], rol='CLIENTE').first()
            if not usuario or not usuario.telefono:
                continue
            ultimo_turno = (
                ReservaEstetica.objects.select_related('servicio')
                .filter(usuario=usuario, fecha=row['ultima_fecha'])
                .first()
            )
            srv_nombre = ultimo_turno.servicio.nombre if ultimo_turno else 'tu tratamiento'
            nombre = usuario.nombre or 'Hola'
            mensaje = (
                f"✦ ¡Hola {nombre}! Hace más de un mes que no te vemos por Violett Estética desde tu última sesión de "
                f"*{srv_nombre}*. ¿Te gustaría que coordinemos un nuevo turno o conocer los paquetes con descuento vigentes?"
            )
            if dry_run:
                self.stdout.write(f"[DRY-RUN] {usuario.email} ({usuario.telefono}) -> última visita {row['ultima_fecha']}")
            else:
                _send_whatsapp_text_or_template(usuario, "", [], mensaje)
                enviados += 1

        self.stdout.write(self.style.SUCCESS(f"[ESTETICA CRON] Recuperación completada. Candidatos: {len(candidatos)}, Enviados: {enviados}"))
