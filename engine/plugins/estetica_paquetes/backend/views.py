# Developed by FireSeed - Fueling Innovation
import datetime
from django.utils import timezone
from rest_framework import viewsets, permissions
from backend_core.plugin_loader import get_plugin_config
from .models import ReglaPaquete, BilleteraCliente
from .serializers import ReglaPaqueteSerializer, BilleteraClienteSerializer


class ReglaPaqueteViewSet(viewsets.ModelViewSet):
    queryset = ReglaPaquete.objects.all().order_by('cantidad_sesiones')
    serializer_class = ReglaPaqueteSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [permissions.AllowAny()]
        return [permissions.IsAdminUser()]


class BilleteraClienteViewSet(viewsets.ModelViewSet):
    serializer_class = BilleteraClienteSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        # Sincronizar automáticamente billeteras vencidas al consultar
        hoy = timezone.localdate()
        BilleteraCliente.objects.filter(estado='ACTIVO', fecha_vencimiento__lt=hoy).update(estado='VENCIDO')

        user = self.request.user
        if user.rol == 'ADMIN':
            qs = BilleteraCliente.objects.select_related('usuario', 'servicio').order_by('-fecha_compra')
            usuario_id = self.request.query_params.get('usuario')
            if usuario_id:
                qs = qs.filter(usuario_id=usuario_id)
            estado = self.request.query_params.get('estado')
            if estado:
                qs = qs.filter(estado=estado)
            return qs
        return BilleteraCliente.objects.select_related('usuario', 'servicio').filter(usuario=user).order_by('-fecha_compra')

    def perform_create(self, serializer):
        sesiones_restantes = serializer.validated_data.get('sesiones_restantes', 0)
        sesiones_totales = serializer.validated_data.get('sesiones_totales', sesiones_restantes)
        fecha_vencimiento = serializer.validated_data.get('fecha_vencimiento')
        if not fecha_vencimiento:
            est_cfg = get_plugin_config('estetica') or {}
            duracion_dias = int(est_cfg.get('duracion_paquete_dias', 30))
            fecha_vencimiento = timezone.localdate() + datetime.timedelta(days=duracion_dias)

        estado = serializer.validated_data.get('estado', 'ACTIVO')
        if sesiones_restantes <= 0:
            estado = 'AGOTADO'
        elif fecha_vencimiento < timezone.localdate():
            estado = 'VENCIDO'
        elif estado == 'AGOTADO' and sesiones_restantes > 0:
            estado = 'ACTIVO'

        billetera = serializer.save(
            sesiones_totales=max(sesiones_totales, sesiones_restantes),
            fecha_vencimiento=fecha_vencimiento,
            estado=estado,
        )

        try:
            from plugins.estetica_agenda.backend.notifications import notificar_billetera_acreditada
            notificar_billetera_acreditada(billetera.usuario, billetera)
        except Exception:
            pass

    def perform_update(self, serializer):
        instance = self.get_object()
        sesiones_restantes = serializer.validated_data.get('sesiones_restantes', instance.sesiones_restantes)
        sesiones_totales = serializer.validated_data.get('sesiones_totales', instance.sesiones_totales)
        if sesiones_restantes > sesiones_totales:
            sesiones_totales = sesiones_restantes
        estado = serializer.validated_data.get('estado', instance.estado)
        if sesiones_restantes <= 0:
            sesiones_restantes = 0
            estado = 'AGOTADO'
        elif estado == 'AGOTADO' and sesiones_restantes > 0:
            estado = 'ACTIVO'
        serializer.save(
            sesiones_restantes=sesiones_restantes,
            sesiones_totales=sesiones_totales,
            estado=estado,
        )
