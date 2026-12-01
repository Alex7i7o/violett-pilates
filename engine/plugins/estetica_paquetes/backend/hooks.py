# Developed by FireSeed - Fueling Innovation
import datetime
from django.utils import timezone
from backend_core.hooks import registry
from backend_core.plugin_loader import get_plugin_config


def on_pago_servicio_regla_confirmado(context, **kwargs):
    usuario = kwargs.get('usuario')
    servicio = kwargs.get('servicio')
    regla = kwargs.get('regla')
    sesiones_directas = kwargs.get('sesiones_directas')

    if not usuario or not servicio:
        return context

    cantidad_sesiones = int(sesiones_directas) if sesiones_directas else (regla.cantidad_sesiones if regla else 0)
    if cantidad_sesiones <= 0:
        return context

    from .models import BilleteraCliente

    est_cfg = get_plugin_config('estetica') or {}
    duracion_dias = int(est_cfg.get('duracion_paquete_dias', 30))

    billetera = BilleteraCliente.objects.create(
        usuario=usuario,
        servicio=servicio,
        sesiones_totales=cantidad_sesiones,
        sesiones_restantes=cantidad_sesiones,
        fecha_vencimiento=timezone.localdate() + datetime.timedelta(days=duracion_dias),
        estado='ACTIVO',
    )

    try:
        from plugins.estetica_agenda.backend.notifications import notificar_billetera_acreditada
        notificar_billetera_acreditada(usuario, billetera)
    except Exception:
        pass

    return context


# Registrar el hook
registry.register('pago_servicio_regla_confirmado', on_pago_servicio_regla_confirmado)
