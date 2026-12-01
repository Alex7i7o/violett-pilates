# Developed by FireSeed - Fueling Innovation
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
import os
import mercadopago
from django.apps import apps
from django.conf import settings
from backend_core.plugin_loader import get_client_config
from backend_core.hooks import registry


def _resolve_frontend_base_url(config: dict) -> str:
    frontend_url = getattr(settings, 'FRONTEND_URL', '') or os.environ.get('FRONTEND_URL', '')
    if frontend_url:
        return frontend_url.rstrip('/')
    domain = str(config.get('domain', '')).strip()
    if domain:
        if not domain.startswith('http://') and not domain.startswith('https://'):
            domain = f"https://{domain}"
        return domain.rstrip('/')
    return "https://violett.com.ar/estetica/app"


def _resolve_webhook_url(request, config: dict) -> str:
    env_webhook = os.environ.get('MP_WEBHOOK_URL', '').strip()
    if env_webhook:
        return env_webhook
    client_id = str(config.get('client_id', '')).lower()
    is_estetica = 'estetica' in client_id
    frontend_url = _resolve_frontend_base_url(config)
    if frontend_url.startswith('https://violett.com.ar'):
        return "https://violett.com.ar/estetica/api/pagos/webhook/" if is_estetica else "https://violett.com.ar/pilates/api/pagos/webhook/"
    try:
        return request.build_absolute_uri('/api/pagos/webhook/')
    except Exception:
        return "https://violett.com.ar/estetica/api/pagos/webhook/" if is_estetica else "https://violett.com.ar/pilates/api/pagos/webhook/"


class CheckoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        plan_id = request.data.get('plan_id')
        servicio_id = request.data.get('servicio_id')
        regla_id = request.data.get('regla_id')
        # Opcional: datos para reservar turno directo tras pagar 1 sesión individual
        fecha_turno = request.data.get('fecha')
        hora_turno = request.data.get('hora_inicio')

        titulo = "Item"
        precio = 0.0
        ref_id = ""
        item_type = ""
        servicio = None
        regla = None

        if plan_id:
            if 'membresias' not in [app.label for app in apps.get_app_configs()]:
                return Response({"detail": "Membresias no está activo."}, status=status.HTTP_400_BAD_REQUEST)
            from plugins.membresias.backend.models import Plan
            try:
                plan = Plan.objects.get(id=plan_id)
                titulo = plan.nombre
                precio = float(plan.precio)
                ref_id = str(plan.id)
                item_type = "plan"
            except Plan.DoesNotExist:
                return Response({"detail": "Plan no encontrado."}, status=status.HTTP_404_NOT_FOUND)

        elif servicio_id and regla_id:
            from plugins.estetica_servicios.backend.models import ServicioEstetica
            from plugins.estetica_paquetes.backend.models import ReglaPaquete
            try:
                servicio = ServicioEstetica.objects.get(id=servicio_id)
                regla = ReglaPaquete.objects.get(id=regla_id)

                precio_base_total = float(servicio.precio_base) * regla.cantidad_sesiones
                descuento = float(regla.descuento_porcentaje) / 100.0
                precio = round(precio_base_total * (1 - descuento), 2)

                titulo = f"Paquete de {regla.cantidad_sesiones} Sesiones: {servicio.nombre}"
                ref_id = f"{servicio.id}_{regla.id}"
                item_type = "servicio_regla"
            except ServicioEstetica.DoesNotExist:
                return Response({"detail": "Servicio no encontrado."}, status=status.HTTP_404_NOT_FOUND)
            except ReglaPaquete.DoesNotExist:
                return Response({"detail": "Regla no encontrada."}, status=status.HTTP_404_NOT_FOUND)

        elif servicio_id:
            # Compra directa de 1 sesión individual (ej. desde BookingFunnel)
            from plugins.estetica_servicios.backend.models import ServicioEstetica
            try:
                servicio = ServicioEstetica.objects.get(id=servicio_id)
                precio = round(float(servicio.precio_base), 2)
                titulo = f"Sesión Individual: {servicio.nombre}"
                if fecha_turno and hora_turno:
                    ref_id = f"{servicio.id}|{fecha_turno}|{hora_turno}"
                    item_type = "servicio_turno"
                else:
                    ref_id = str(servicio.id)
                    item_type = "servicio_sesion"
            except ServicioEstetica.DoesNotExist:
                return Response({"detail": "Servicio no encontrado."}, status=status.HTTP_404_NOT_FOUND)
        else:
            return Response({"detail": "Faltan parámetros."}, status=status.HTTP_400_BAD_REQUEST)

        config = get_client_config()
        pagos_cfg = config.get('plugin_config', {}).get('pagos', {})
        metodo = pagos_cfg.get('metodo_activo', 'alias')

        if metodo == 'sin_cobro' and item_type in ('servicio_regla', 'servicio_sesion'):
            # Modo sin cobro online activo (equivalente a Toggle MP OFF en WordPress)
            registry.execute(
                'pago_servicio_regla_confirmado',
                {},
                usuario=request.user,
                servicio=servicio,
                regla=regla,
                sesiones_directas=1 if item_type == 'servicio_sesion' else None,
            )
            return Response({
                "type": "free",
                "message": "Paquete acreditado automáticamente en tu billetera."
            }, status=status.HTTP_200_OK)

        if metodo == 'alias':
            return Response({
                "type": "alias",
                "info": pagos_cfg.get('alias_info', {}),
                "precio": precio,
                "titulo": titulo,
            })

        if metodo == 'mercadopago':
            mp_cfg = pagos_cfg.get('mercadopago', {})
            access_token = os.environ.get('MP_ACCESS_TOKEN') or mp_cfg.get('access_token')
            if not access_token:
                return Response({"detail": "MercadoPago no configurado."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            sdk = mercadopago.SDK(access_token)
            frontend_base = _resolve_frontend_base_url(config)
            is_estetica = 'estetica' in str(config.get('client_id', '')).lower()
            return_path = "/mi-cuenta" if is_estetica else "/perfil"

            preference_data = {
                "items": [
                    {
                        "title": titulo,
                        "quantity": 1,
                        "unit_price": float(precio),
                        "currency_id": "ARS"
                    }
                ],
                "payer": {
                    "email": request.user.email,
                    "name": request.user.nombre,
                    "surname": request.user.apellido
                },
                "external_reference": f"{request.user.id}_{item_type}_{ref_id}",
                "notification_url": _resolve_webhook_url(request, config),
                "back_urls": {
                    "success": f"{frontend_base}{return_path}?payment=success",
                    "failure": f"{frontend_base}{return_path}?payment=failure",
                    "pending": f"{frontend_base}{return_path}?payment=pending"
                }
            }
            if frontend_base.startswith("https://"):
                preference_data["auto_return"] = "approved"

            preference_response = sdk.preference().create(preference_data)
            preference = preference_response.get("response", {})

            if not preference.get("init_point"):
                return Response(
                    {"detail": "No se pudo generar la preferencia de Mercado Pago.", "mp_error": preference},
                    status=status.HTTP_502_BAD_GATEWAY
                )

            return Response({
                "type": "mercadopago",
                "init_point": preference["init_point"],
                "preference_id": preference["id"]
            })

        return Response({"detail": "Método de pago no soportado."}, status=status.HTTP_400_BAD_REQUEST)
