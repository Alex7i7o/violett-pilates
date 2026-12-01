# Developed by FireSeed - Fueling Innovation
import datetime
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_time
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import api_view, permission_classes, action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from backend_core.plugin_loader import get_plugin_config
from core.models import Usuario
from .models import DisponibilidadDia, ReservaEstetica
from .notifications import (
    notificar_reserva_estetica_creada,
    notificar_reserva_estetica_reprogramada,
    notificar_reserva_estetica_cancelada,
)
from .google_calendar_service import (
    crear_evento_calendario,
    actualizar_evento_calendario,
    cancelar_evento_calendario,
    consultar_ocupados_google,
)
from .serializers import DisponibilidadDiaSerializer, ReservaEsteticaSerializer
from plugins.estetica_servicios.backend.models import ServicioEstetica
from plugins.estetica_paquetes.backend.models import BilleteraCliente


def _get_estetica_rules() -> dict:
    est_cfg = get_plugin_config('estetica') or {}
    core_cfg = get_plugin_config('core') or {}
    pagos_cfg = get_plugin_config('pagos') or {}
    return {
        'horas_limite_cancelacion': int(
            est_cfg.get('horas_limite_cancelacion', core_cfg.get('horas_limite_cancelacion', 24))
        ),
        'margen_reserva_minutos': int(est_cfg.get('margen_reserva_minutos', 30)),
        'metodo_pago_activo': pagos_cfg.get('metodo_activo', 'alias'),
    }


def calcular_hora_fin(fecha: datetime.date, hora_inicio: datetime.time, duracion_minutos: int) -> datetime.time:
    dt_inicio = datetime.datetime.combine(fecha, hora_inicio)
    dt_fin = dt_inicio + datetime.timedelta(minutes=duracion_minutos)
    return dt_fin.time()


def _validar_regla_anticipacion(reserva: ReservaEstetica, is_admin: bool):
    """
    Aplica la regla de anticipación (por defecto 24hs con 5 min de gracia) para pacientes.
    Los administradores pueden modificar/cancelar en cualquier momento.
    """
    if is_admin:
        return
    rules = _get_estetica_rules()
    horas_limite = rules['horas_limite_cancelacion']
    if horas_limite <= 0:
        return

    now_local = timezone.localtime(timezone.now())
    turno_naive = datetime.datetime.combine(reserva.fecha, reserva.hora_inicio)
    turno_local = timezone.make_aware(turno_naive, now_local.tzinfo)
    diff_seconds = (turno_local - now_local).total_seconds()

    # Margen de gracia de 5 minutos (300 segundos), igual que en la versión WordPress
    if diff_seconds < (horas_limite * 3600 - 300):
        raise ValidationError({
            'detail': f'Solo con {horas_limite}hs de anticipación se puede modificar o cancelar un turno.'
        })


def verificar_solapamiento(fecha: datetime.date, hora_inicio: datetime.time, hora_fin: datetime.time, exclude_id=None) -> bool:
    qs = ReservaEstetica.objects.filter(fecha=fecha).exclude(estado='CANCELADA')
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    start_dt = datetime.datetime.combine(fecha, hora_inicio)
    end_dt = datetime.datetime.combine(fecha, hora_fin)
    for r in qs:
        r_start = datetime.datetime.combine(fecha, r.hora_inicio)
        r_end = datetime.datetime.combine(fecha, r.hora_fin)
        if r_end <= r_start:
            r_end = r_start + datetime.timedelta(minutes=r.servicio.duracion_minutos)
        if (start_dt < r_end) and (end_dt > r_start):
            return True
    return False


def devolver_sesion_billetera(usuario, servicio) -> bool:
    hoy = timezone.localdate()
    billetera = BilleteraCliente.objects.filter(
        usuario=usuario,
        servicio=servicio,
        estado__in=['ACTIVO', 'AGOTADO'],
        fecha_vencimiento__gte=hoy,
    ).order_by('-fecha_compra').first()
    if not billetera:
        return False
    billetera.sesiones_restantes += 1
    if billetera.sesiones_restantes > billetera.sesiones_totales:
        billetera.sesiones_totales = billetera.sesiones_restantes
    if billetera.sesiones_restantes > 0 and billetera.estado == 'AGOTADO':
        billetera.estado = 'ACTIVO'
    billetera.save()
    return True


def marcar_billeteras_vencidas(usuario=None):
    hoy = timezone.localdate()
    qs = BilleteraCliente.objects.filter(estado='ACTIVO', fecha_vencimiento__lt=hoy)
    if usuario is not None:
        qs = qs.filter(usuario=usuario)
    qs.update(estado='VENCIDO')


class DisponibilidadDiaViewSet(viewsets.ModelViewSet):
    queryset = DisponibilidadDia.objects.all().order_by('dia_semana')
    serializer_class = DisponibilidadDiaSerializer
    permission_classes = [permissions.IsAdminUser]


class ReservaEsteticaViewSet(viewsets.ModelViewSet):
    serializer_class = ReservaEsteticaSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = ReservaEstetica.objects.select_related('usuario', 'servicio').order_by('fecha', 'hora_inicio')
        if self.request.user.rol != 'ADMIN':
            qs = qs.filter(usuario=self.request.user)
        else:
            usuario_id = self.request.query_params.get('usuario')
            if usuario_id:
                qs = qs.filter(usuario_id=usuario_id)

        fecha = self.request.query_params.get('fecha')
        if fecha:
            qs = qs.filter(fecha=fecha)

        fecha_desde = self.request.query_params.get('fecha_desde')
        if fecha_desde:
            qs = qs.filter(fecha__gte=fecha_desde)

        fecha_hasta = self.request.query_params.get('fecha_hasta')
        if fecha_hasta:
            qs = qs.filter(fecha__lte=fecha_hasta)

        estado = self.request.query_params.get('estado')
        if estado:
            qs = qs.filter(estado=estado)

        servicio_id = self.request.query_params.get('servicio')
        if servicio_id:
            qs = qs.filter(servicio_id=servicio_id)

        return qs

    def perform_create(self, serializer):
        servicio = serializer.validated_data.get('servicio')
        fecha = serializer.validated_data.get('fecha')
        hora_inicio = serializer.validated_data.get('hora_inicio')
        hora_fin = serializer.validated_data.get('hora_fin')

        if not hora_fin or hora_fin <= hora_inicio:
            hora_fin = calcular_hora_fin(fecha, hora_inicio, servicio.duracion_minutos)

        if verificar_solapamiento(fecha, hora_inicio, hora_fin):
            raise ValidationError({'detail': 'El horario seleccionado ya se encuentra ocupado por otro turno.'})

        is_admin = self.request.user.rol == 'ADMIN'
        target_user = self.request.user
        if is_admin:
            explicit_user = serializer.validated_data.get('usuario')
            usuario_id_param = self.request.data.get('usuario_id') or self.request.data.get('usuario')
            if explicit_user:
                target_user = explicit_user
            elif usuario_id_param:
                try:
                    target_user = Usuario.objects.get(id=usuario_id_param)
                except Usuario.DoesNotExist:
                    raise ValidationError({'detail': 'El paciente seleccionado no existe.'})

        rules = _get_estetica_rules()
        metodo_pago = rules['metodo_pago_activo']
        descontar_raw = self.request.data.get('descontar_credito', True)
        descontar_credito = descontar_raw not in [False, 'false', 'False', '0', 0] if is_admin else True

        # Actualizar billeteras vencidas FUERA de la transacción de reserva para persistir el estado VENCIDO incluso si falla el booking
        marcar_billeteras_vencidas(usuario=target_user)
        hoy = timezone.localdate()

        with transaction.atomic():
            if descontar_credito:
                billetera = BilleteraCliente.objects.select_for_update().filter(
                    usuario=target_user,
                    servicio=servicio,
                    estado='ACTIVO',
                    sesiones_restantes__gt=0,
                    fecha_vencimiento__gte=hoy,
                ).order_by('fecha_vencimiento', 'fecha_compra').first()

                if billetera:
                    billetera.sesiones_restantes -= 1
                    if billetera.sesiones_restantes <= 0:
                        billetera.sesiones_restantes = 0
                        billetera.estado = 'AGOTADO'
                    billetera.save()
                elif not is_admin and metodo_pago == 'sin_cobro':
                    # Modo sin cobro online activo (equivalente a Toggle MP OFF en WordPress)
                    pass
                else:
                    if is_admin:
                        raise ValidationError({
                            'detail': 'El paciente no tiene sesiones vigentes en su billetera para este servicio. Podés acreditarle sesiones desde su ficha o desmarcar "Descontar sesión de billetera".'
                        })
                    raise ValidationError({
                        'detail': 'No tenés sesiones vigentes para este servicio. Por favor, adquirí un paquete en la tienda.'
                    })

            reserva = serializer.save(usuario=target_user, hora_fin=hora_fin)

        # Sincronización con Google Calendar (sin romper la transacción si falla conexión externa)
        try:
            event_id = crear_evento_calendario(reserva)
            if event_id:
                reserva.google_event_id = event_id
                reserva.save(update_fields=['google_event_id'])
        except Exception as e:
            print('[GOOGLE CALENDAR] Error sincronizando creación de turno:', e)

        # Notificaciones reales (WhatsApp, Email, WebPush) tras confirmar commit
        transaction.on_commit(lambda: notificar_reserva_estetica_creada(target_user, reserva))

    def perform_update(self, serializer):
        instance = self.get_object()
        old_estado = instance.estado

        servicio = serializer.validated_data.get('servicio', instance.servicio)
        fecha = serializer.validated_data.get('fecha', instance.fecha)
        hora_inicio = serializer.validated_data.get('hora_inicio', instance.hora_inicio)
        hora_fin = serializer.validated_data.get('hora_fin')
        new_estado = serializer.validated_data.get('estado', instance.estado)

        if not hora_fin or hora_fin <= hora_inicio or hora_inicio != instance.hora_inicio or servicio != instance.servicio:
            hora_fin = calcular_hora_fin(fecha, hora_inicio, servicio.duracion_minutos)

        if new_estado != 'CANCELADA' and (fecha != instance.fecha or hora_inicio != instance.hora_inicio):
            if verificar_solapamiento(fecha, hora_inicio, hora_fin, exclude_id=instance.id):
                raise ValidationError({'detail': 'El nuevo horario seleccionado ya se encuentra ocupado.'})

        reserva = serializer.save(hora_fin=hora_fin)

        try:
            actualizar_evento_calendario(reserva)
        except Exception as e:
            print('[GOOGLE CALENDAR] Error actualizando turno en Calendar:', e)

        devolver_raw = self.request.data.get('devolver_credito', False)
        devolver_credito = devolver_raw in [True, 'true', 'True', '1', 1]
        if old_estado != 'CANCELADA' and new_estado == 'CANCELADA' and devolver_credito:
            devolver_sesion_billetera(reserva.usuario, reserva.servicio)

    @action(detail=True, methods=['post'])
    def cancelar(self, request, pk=None):
        reserva = self.get_object()
        if reserva.estado == 'CANCELADA':
            return Response({'detail': 'Este turno ya se encuentra cancelado.'}, status=status.HTTP_400_BAD_REQUEST)

        is_admin = request.user.rol == 'ADMIN'
        _validar_regla_anticipacion(reserva, is_admin)

        devolver_raw = request.data.get('devolver_credito', True)
        devolver_credito = devolver_raw not in [False, 'false', 'False', '0', 0] if is_admin else True

        credito_devuelto = False
        if devolver_credito:
            credito_devuelto = devolver_sesion_billetera(reserva.usuario, reserva.servicio)

        reserva.estado = 'CANCELADA'
        reserva.save()

        try:
            cancelar_evento_calendario(reserva)
        except Exception as e:
            print('[GOOGLE CALENDAR] Error cancelando evento:', e)

        try:
            notificar_reserva_estetica_cancelada(reserva.usuario, reserva, credito_devuelto=credito_devuelto)
        except Exception as e:
            print('[NOTIFICACIONES ESTETICA] Error enviando aviso de cancelación:', e)

        data = self.get_serializer(reserva).data
        data['credito_devuelto'] = credito_devuelto
        return Response(data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'])
    def reprogramar(self, request, pk=None):
        reserva = self.get_object()
        if reserva.estado == 'CANCELADA':
            return Response({'detail': 'No se puede reprogramar un turno cancelado.'}, status=status.HTTP_400_BAD_REQUEST)

        is_admin = request.user.rol == 'ADMIN'
        _validar_regla_anticipacion(reserva, is_admin)

        fecha_str = request.data.get('fecha')
        hora_str = request.data.get('hora_inicio')
        if not fecha_str or not hora_str:
            return Response({'detail': 'Debes indicar la nueva fecha y hora_inicio.'}, status=status.HTTP_400_BAD_REQUEST)

        nueva_fecha = parse_date(str(fecha_str))
        if len(str(hora_str)) == 5:
            hora_str = f"{hora_str}:00"
        nueva_hora = parse_time(str(hora_str))

        if not nueva_fecha or not nueva_hora:
            return Response({'detail': 'Formato de fecha u hora inválido.'}, status=status.HTTP_400_BAD_REQUEST)

        nueva_hora_fin = calcular_hora_fin(nueva_fecha, nueva_hora, reserva.servicio.duracion_minutos)

        if verificar_solapamiento(nueva_fecha, nueva_hora, nueva_hora_fin, exclude_id=reserva.id):
            return Response({'detail': 'El horario seleccionado ya se encuentra ocupado.'}, status=status.HTTP_400_BAD_REQUEST)

        reserva.fecha = nueva_fecha
        reserva.hora_inicio = nueva_hora
        reserva.hora_fin = nueva_hora_fin
        reserva.estado = 'CONFIRMADA'
        reserva.save()

        try:
            actualizar_evento_calendario(reserva)
        except Exception as e:
            print('[GOOGLE CALENDAR] Error reprogramando evento:', e)

        try:
            notificar_reserva_estetica_reprogramada(reserva.usuario, reserva)
        except Exception as e:
            print('[NOTIFICACIONES ESTETICA] Error enviando aviso de reprogramación:', e)

        return Response(self.get_serializer(reserva).data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def get_disponibilidad(request):
    fecha_str = request.query_params.get('fecha')
    servicio_id = request.query_params.get('servicio_id')
    exclude_reserva_id = request.query_params.get('exclude_reserva_id')

    if not fecha_str or not servicio_id:
        return Response({'error': 'Faltan parámetros fecha y servicio_id'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        fecha = parse_date(fecha_str)
        if not fecha:
            raise ValueError
    except ValueError:
        return Response({'error': 'Formato de fecha inválido (YYYY-MM-DD)'}, status=status.HTTP_400_BAD_REQUEST)

    hoy = timezone.localdate()
    if fecha < hoy:
        return Response([])

    try:
        servicio = ServicioEstetica.objects.get(id=servicio_id)
    except ServicioEstetica.DoesNotExist:
        return Response({'error': 'Servicio no encontrado'}, status=status.HTTP_404_NOT_FOUND)

    dia_semana = fecha.weekday()
    try:
        dia_config = DisponibilidadDia.objects.get(dia_semana=dia_semana, is_active=True)
    except DisponibilidadDia.DoesNotExist:
        return Response([])  # No abre ese día

    reservas_dia = ReservaEstetica.objects.filter(fecha=fecha).exclude(estado='CANCELADA')
    if exclude_reserva_id:
        reservas_dia = reservas_dia.exclude(id=exclude_reserva_id)

    ocupados_google = []
    try:
        ocupados_google = consultar_ocupados_google(fecha)
    except Exception as e:
        print('[GOOGLE CALENDAR] Error consultando FreeBusy:', e)

    rules = _get_estetica_rules()
    now_local = timezone.localtime(timezone.now())
    min_allowed_dt = None
    if fecha == hoy:
        min_allowed_dt = (now_local + datetime.timedelta(minutes=rules['margen_reserva_minutos'])).replace(tzinfo=None)

    slots = []
    current_time = datetime.datetime.combine(fecha, dia_config.hora_apertura)
    close_time = datetime.datetime.combine(fecha, dia_config.hora_cierre)
    duracion = datetime.timedelta(minutes=servicio.duracion_minutos)

    break_start = None
    break_end = None
    if dia_config.break_inicio and dia_config.break_fin:
        break_start = datetime.datetime.combine(fecha, dia_config.break_inicio)
        break_end = datetime.datetime.combine(fecha, dia_config.break_fin)

    while current_time + duracion <= close_time:
        slot_end = current_time + duracion
        slot_start_time = current_time.time()
        slot_end_time = slot_end.time()

        # Descartar horarios pasados si se consulta el día de hoy
        if min_allowed_dt and current_time < min_allowed_dt:
            current_time += duracion
            continue

        # Check breaks
        is_break = False
        if break_start and break_end:
            if (current_time < break_end) and (slot_end > break_start):
                is_break = True

        # Check local DB bookings
        is_reserved = False
        for r in reservas_dia:
            r_start = datetime.datetime.combine(fecha, r.hora_inicio)
            r_end = datetime.datetime.combine(fecha, r.hora_fin)
            if r_end <= r_start:
                r_end = r_start + datetime.timedelta(minutes=r.servicio.duracion_minutos)
            if (current_time < r_end) and (slot_end > r_start):
                is_reserved = True
                break

        # Check Google Calendar FreeBusy
        is_google_busy = False
        for g_start, g_end in ocupados_google:
            if (slot_start_time < g_end) and (slot_end_time > g_start):
                is_google_busy = True
                break

        if not is_break and not is_reserved and not is_google_busy:
            slots.append(current_time.strftime('%H:%M'))

        current_time += duracion

    return Response(slots)
