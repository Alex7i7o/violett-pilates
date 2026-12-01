# Developed by FireSeed - Fueling Innovation
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
import mercadopago
import os
import logging
from backend_core.hooks import registry
from backend_core.plugin_loader import get_client_config

logger = logging.getLogger(__name__)


class MercadoPagoWebhookView(APIView):
    authentication_classes = []  # No requiere auth para el webhook
    permission_classes = []

    def post(self, request, *args, **kwargs):
        topic = request.query_params.get("topic") or request.data.get("type")

        if topic == "payment":
            payment_id = request.query_params.get("id") or request.data.get("data", {}).get("id")

            if not payment_id:
                return Response({"status": "ignored"}, status=status.HTTP_200_OK)

            try:
                config = get_client_config()
                mp_cfg = config.get('plugin_config', {}).get('pagos', {}).get('mercadopago', {})
                access_token = os.environ.get('MP_ACCESS_TOKEN') or mp_cfg.get('access_token')
            except Exception:
                access_token = os.environ.get('MP_ACCESS_TOKEN')

            if not access_token:
                return Response({"status": "error", "detail": "Missing MP_ACCESS_TOKEN"}, status=500)

            sdk = mercadopago.SDK(access_token)
            payment_info = sdk.payment().get(payment_id)

            if payment_info.get("status") == 200:
                payment = payment_info["response"]
                if payment.get("status") == "approved":
                    external_reference = payment.get("external_reference")
                    if external_reference:
                        try:
                            # Formato: user_id_itemtype_refid
                            parts = external_reference.split('_', 2)
                            user_id = parts[0]
                            item_type = parts[1]
                            ref_id = parts[2]

                            from core.models import Usuario
                            usuario = Usuario.objects.get(id=user_id)

                            if item_type == 'plan':
                                from plugins.membresias.backend.models import Plan
                                plan = Plan.objects.get(id=ref_id)
                                registry.execute('pago_confirmado', {}, usuario=usuario, plan=plan, payment_id=payment_id)
                            elif item_type == 'servicio_regla':
                                s_id, r_id = ref_id.split('_', 1)
                                from plugins.estetica_servicios.backend.models import ServicioEstetica
                                from plugins.estetica_paquetes.backend.models import ReglaPaquete
                                servicio = ServicioEstetica.objects.get(id=s_id)
                                regla = ReglaPaquete.objects.get(id=r_id)
                                registry.execute(
                                    'pago_servicio_regla_confirmado',
                                    {},
                                    usuario=usuario,
                                    servicio=servicio,
                                    regla=regla,
                                    payment_id=payment_id,
                                )
                            elif item_type == 'servicio_sesion':
                                from plugins.estetica_servicios.backend.models import ServicioEstetica
                                servicio = ServicioEstetica.objects.get(id=ref_id)
                                registry.execute(
                                    'pago_servicio_regla_confirmado',
                                    {},
                                    usuario=usuario,
                                    servicio=servicio,
                                    regla=None,
                                    sesiones_directas=1,
                                    payment_id=payment_id,
                                )
                            elif item_type == 'servicio_turno':
                                s_id, fecha_str, hora_str = ref_id.split('|', 2)
                                from plugins.estetica_servicios.backend.models import ServicioEstetica
                                servicio = ServicioEstetica.objects.get(id=s_id)
                                registry.execute(
                                    'pago_servicio_turno_confirmado',
                                    {},
                                    usuario=usuario,
                                    servicio=servicio,
                                    fecha_str=fecha_str,
                                    hora_str=hora_str,
                                    payment_id=payment_id,
                                )
                        except Exception as e:
                            logger.error(f"[MP WEBHOOK ERROR] {e}")

        return Response({"status": "ok"}, status=status.HTTP_200_OK)
