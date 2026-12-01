# Developed by FireSeed - Fueling Innovation
from django.core.management.base import BaseCommand
from django.utils import timezone
from plugins.estetica_paquetes.backend.models import BilleteraCliente


class Command(BaseCommand):
    help = "Marca como VENCIDO todas las billeteras activas de Estética cuya fecha_vencimiento ya pasó."

    def handle(self, *args, **options):
        hoy = timezone.localdate()
        updated = BilleteraCliente.objects.filter(
            estado='ACTIVO',
            fecha_vencimiento__lt=hoy,
        ).update(estado='VENCIDO')
        self.stdout.write(self.style.SUCCESS(f"[ESTETICA CRON] Billeteras marcadas como VENCIDO: {updated}"))
