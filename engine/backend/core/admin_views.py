from django.db import transaction
from rest_framework import viewsets, views
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAdminUser
from .models import Clase, PlantillaTurno, Turno, Reserva, Usuario
from .serializers import ClaseSerializer, PlantillaTurnoSerializer, AdminTurnoSerializer, AdminReservaSerializer, AdminUsuarioSerializer

class DashboardStatsView(views.APIView):
    permission_classes = [IsAdminUser]
    def get(self, request):
        return Response({'usuarios': Usuario.objects.count(), 'turnos': Turno.objects.count()})

class AdminTurnoViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminUser]
    queryset = Turno.objects.all()
    serializer_class = AdminTurnoSerializer
    
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        delete_future = request.query_params.get('future') == 'true'
        
        if delete_future:
            from backend_core.hooks import registry
            registry.execute(
                "after_slot_destroyed", 
                {}, 
                clase_id=instance.clase_id, 
                dia_semana=instance.fecha.isoweekday(), 
                hora_inicio=instance.hora_inicio
            )
            
            from core.models import PlantillaTurno
            if instance.plantilla:
                instance.plantilla.delete()
            else:
                PlantillaTurno.objects.filter(
                    clase_id=instance.clase_id,
                    dia_semana=instance.fecha.isoweekday(),
                    hora_inicio=instance.hora_inicio
                ).delete()
            
            future_turnos = Turno.objects.filter(
                clase_id=instance.clase_id,
                fecha__gte=instance.fecha,
                hora_inicio=instance.hora_inicio
            )
            target_weekday = instance.fecha.isoweekday()
            ids_to_delete = [t.id for t in future_turnos if t.fecha.isoweekday() == target_weekday]
            if ids_to_delete:
                Turno.objects.filter(id__in=ids_to_delete).delete()
            else:
                instance.delete()
            
            return Response(status=204)
            
        # Cancelación puntual de esta fecha específica (no eliminar fila para que generar_turnos_desde_plantillas no la regenere)
        with transaction.atomic():
            instance.estado = 'CANCELADO'
            instance.cupo_actual = 0
            
            # Reembolsar y cancelar a tiempo todas las reservas activas
            reservas_activas = list(instance.reservas.filter(
                estado__in=['CONFIRMADA', 'PENDIENTE']
            ).select_related('usuario'))
            
            for res in reservas_activas:
                res.estado = 'CANCELADA_TIEMPO'
                res.save()
                # Reintegrar crédito a la alumna
                try:
                    from plugins.membresias.backend.models import ReservaMembresia, Suscripcion
                    rm = ReservaMembresia.objects.filter(reserva=res).first()
                    sub = None
                    if rm:
                        sub = rm.suscripcion
                        rm.delete()
                    elif getattr(res, 'usuario', None):
                        sub = Suscripcion.objects.filter(usuario=res.usuario, estado__in=['ACTIVO', 'AGOTADO']).order_by('-fecha_inicio').first()
                    if sub:
                        sub.clases_restantes += 1
                        if sub.estado == 'AGOTADO':
                            sub.estado = 'ACTIVO'
                        sub.save(update_fields=['clases_restantes', 'estado'])
                except Exception as ex_ref:
                    import logging
                    logging.getLogger(__name__).warning(f'Error reintegrando credito en cancelacion puntual: {ex_ref}')
            
            instance.save()
            
            # Notificar formalmente que la clase fue cancelada por la administración
            from backend_core.hooks import registry
            try:
                registry.execute('turno_cancelado_por_falta_cupo', instance)
            except Exception:
                pass

            # Notificar al profesor/a asignado de la cancelación
            try:
                profesor = getattr(instance, 'profesor', None)
                if not profesor:
                    try:
                        from plugins.asistente.backend.tools.profesores_tools import obtener_profesor_de_turno
                        profesor = obtener_profesor_de_turno(instance)
                    except Exception:
                        pass
                if profesor:
                    from plugins.comunicaciones.backend.whatsapp_service import notificar_profesor_cambio_clase
                    notificar_profesor_cambio_clase(profesor, instance, motivo="Cancelada por administración", accion="cancelada")
            except Exception as ex_prof:
                import logging
                logging.getLogger(__name__).warning(f'Error notificando al profesor de cancelacion: {ex_prof}')
                
        return Response(status=204)

    @action(detail=True, methods=['post'], url_path='apartar-manual')
    def apartar_manual(self, request, pk=None):
        turno = self.get_object()
        nombre = request.data.get('nombre', '').strip()
        telefono = request.data.get('telefono', '').strip()
        
        if not nombre:
            return Response({'detail': 'El nombre de la alumna es obligatorio.'}, status=400)
            
        if turno.cupo_actual <= 0:
            return Response({'detail': 'No hay cupos disponibles en este turno.'}, status=400)
            
        with transaction.atomic():
            reserva = Reserva.objects.create(
                turno=turno,
                usuario=None,
                nombre_temporal=nombre,
                telefono_temporal=telefono,
                tipo_reserva='MANUAL_TEMPORAL',
                es_recurrente=False,
                estado='CONFIRMADA'
            )
            turno.cupo_actual = max(0, turno.cupo_actual - 1)
            turno.save()
            
            from backend_core.hooks import registry
            registry.execute('reserva_creada', reserva)
            
        return Response(AdminReservaSerializer(reserva).data, status=201)

    @action(detail=True, methods=['post'], url_path='agregar-alumna')
    def agregar_alumna(self, request, pk=None):
        turno = self.get_object()
        usuario_id = request.data.get('usuario_id')
        nombre = request.data.get('nombre', '').strip()
        telefono = request.data.get('telefono', '').strip()
        forzar = request.data.get('forzar', False)
        if isinstance(forzar, str):
            forzar = forzar.lower() in ['true', '1', 'yes']

        if turno.cupo_actual <= 0:
            return Response({'detail': 'No hay cupos disponibles en este turno puntual.'}, status=400)

        with transaction.atomic():
            if usuario_id:
                try:
                    usuario = Usuario.objects.get(id=usuario_id)
                except Usuario.DoesNotExist:
                    return Response({'detail': 'Alumna no encontrada.'}, status=404)

                if Reserva.objects.filter(turno=turno, usuario=usuario, estado='CONFIRMADA').exists():
                    return Response({'detail': f'{usuario.nombre} ya está inscripta en este turno.'}, status=400)

                from core.services import analizar_creditos_y_motivo_alumna, registrar_log_movimiento
                tiene_creditos, creditos_libres, motivo_creditos, futuras_list, sub = analizar_creditos_y_motivo_alumna(usuario, target_date=turno.fecha)

                if not tiene_creditos and not forzar:
                    return Response({
                        'sin_creditos': True,
                        'detail': f"{usuario.nombre} no tiene créditos disponibles en su plan.",
                        'motivo': motivo_creditos,
                        'reservas_futuras': futuras_list
                    }, status=400)

                reserva = Reserva.objects.create(
                    turno=turno,
                    usuario=usuario,
                    tipo_reserva='REGISTRADO',
                    es_recurrente=False,
                    estado='CONFIRMADA'
                )

                if sub:
                    try:
                        from plugins.membresias.backend.models import ReservaMembresia
                        ReservaMembresia.objects.create(reserva=reserva, suscripcion=sub)
                        if sub.clases_restantes > 0:
                            sub.clases_restantes -= 1
                            if sub.clases_restantes <= 0:
                                sub.estado = 'AGOTADO'
                            sub.save()
                    except Exception as e:
                        import logging
                        logging.getLogger(__name__).warning(f'Error asociando membresia: {e}')

                realizado_por = getattr(request.user, 'nombre', '') or getattr(request.user, 'email', '') or 'Administración'
                motivo_log = 'Inscripción autorizada desde administración sin créditos' if not tiene_creditos else 'Inscripción desde panel de agenda'
                registrar_log_movimiento(
                    usuario=usuario,
                    turno=turno,
                    tipo_movimiento='RESERVA_CREADA',
                    reserva=reserva,
                    estado_anterior='',
                    estado_nuevo='CONFIRMADA',
                    realizado_por=realizado_por,
                    motivo=motivo_log
                )

            elif nombre:
                reserva = Reserva.objects.create(
                    turno=turno,
                    usuario=None,
                    nombre_temporal=nombre,
                    telefono_temporal=telefono,
                    tipo_reserva='MANUAL_TEMPORAL',
                    es_recurrente=False,
                    estado='CONFIRMADA'
                )
            else:
                return Response({'detail': 'Debe seleccionar una alumna o ingresar su nombre.'}, status=400)

            turno.cupo_actual = max(0, turno.cupo_actual - 1)
            turno.save()

            from backend_core.hooks import registry
            try:
                registry.execute('reserva_creada', reserva)
            except Exception:
                pass

        return Response(AdminReservaSerializer(reserva).data, status=201)

    def perform_create(self, serializer):
        instance = serializer.save()
        alumnos = self.request.data.get('alumnos', [])
        from backend_core.hooks import registry
        for alumno_id in alumnos:
            usuario = Usuario.objects.filter(id=alumno_id).first()
            if usuario:
                r_new = Reserva.objects.create(turno=instance, usuario=usuario, estado='CONFIRMADA')
                instance.cupo_actual = max(0, instance.cupo_actual - 1)
                try:
                    registry.execute('reserva_creada', r_new)
                except Exception as ex:
                    import logging
                    logging.getLogger(__name__).warning(f"Error hook reserva_creada en perform_create: {ex}")
        
        alumnos_manuales = self.request.data.get('alumnos_manuales', [])
        for manual in alumnos_manuales:
            nom = manual.get('nombre') or manual.get('nombre_temporal') or ''
            tel = manual.get('telefono') or manual.get('telefono_temporal') or ''
            if nom:
                Reserva.objects.create(
                    turno=instance,
                    usuario=None,
                    nombre_temporal=nom,
                    telefono_temporal=tel,
                    tipo_reserva='MANUAL_TEMPORAL',
                    estado='CONFIRMADA'
                )
                instance.cupo_actual = max(0, instance.cupo_actual - 1)
        instance.save()
        
        from backend_core.hooks import registry
        registry.execute("after_turno_created_manual", self.request.data, instance=instance)

    def perform_update(self, serializer):
        old_turno = Turno.objects.filter(id=serializer.instance.id).first()
        old_fecha = old_turno.fecha if old_turno else None
        old_hora = old_turno.hora_inicio if old_turno else None

        instance = serializer.save()
        from backend_core.hooks import registry
        alumnos = self.request.data.get('alumnos', None)
        if alumnos is not None:
            current_reservas = Reserva.objects.filter(turno=instance, usuario__isnull=False).exclude(estado__in=['CANCELADA_TIEMPO', 'CANCELADA_TARDIA'])
            current_alumnos_ids = set(str(u_id) for u_id in current_reservas.values_list('usuario_id', flat=True))
            new_alumnos_ids = set(str(a) for a in alumnos)
            
            # To add
            for alumno_id in new_alumnos_ids - current_alumnos_ids:
                usuario = Usuario.objects.filter(id=alumno_id).first()
                if usuario:
                    r_new = Reserva.objects.create(turno=instance, usuario=usuario, estado='CONFIRMADA')
                    instance.cupo_actual = max(0, instance.cupo_actual - 1)
                    try:
                        registry.execute('reserva_creada', r_new)
                    except Exception as ex:
                        import logging
                        logging.getLogger(__name__).warning(f"Error hook reserva_creada en perform_update: {ex}")
            
            # To remove
            for reserva in current_reservas:
                if str(reserva.usuario_id) not in new_alumnos_ids:
                    reserva.estado = 'CANCELADA_TIEMPO'
                    reserva.save()
                    instance.cupo_actual += 1
                    try:
                        registry.execute('reserva_cancelada_a_tiempo', reserva)
                    except Exception as ex:
                        import logging
                        logging.getLogger(__name__).warning(f"Error hook reserva_cancelada en perform_update: {ex}")
            instance.save()

        # Si cambió el día o la hora del turno, avisar a todas las alumnas activas inscriptas
        if old_fecha and old_hora and (old_fecha != instance.fecha or old_hora != instance.hora_inicio):
            try:
                from plugins.comunicaciones.backend.whatsapp_service import notificar_reprogramacion_alumna
                reservas_activas = instance.reservas.filter(estado='CONFIRMADA', usuario__isnull=False).select_related('usuario')
                for r in reservas_activas:
                    notificar_reprogramacion_alumna(r.usuario, instance, old_turno)
            except Exception as ex:
                import logging
                logging.getLogger(__name__).warning(f"Error notificando reprogramación de turno: {ex}")
                    
        registry.execute("after_turno_updated_manual", self.request.data, instance=instance)

class AdminReservaViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminUser]
    queryset = Reserva.objects.all()
    serializer_class = AdminReservaSerializer

    @action(detail=True, methods=['patch', 'post'], url_path='asistencia')
    def asistencia(self, request, pk=None):
        reserva = self.get_object()
        estado = request.data.get('estado') or request.data.get('nuevo_estado')
        motivo = request.data.get('motivo', 'Actualización manual de asistencia')
        ajustar_credito = request.data.get('ajustar_credito', True)
        if isinstance(ajustar_credito, str):
            ajustar_credito = ajustar_credito.lower() != 'false'
        
        from core.services import corregir_asistencia_reserva
        realizado_por = getattr(request.user, 'nombre', '') or getattr(request.user, 'email', '') or 'Administración'
        ok, msg, res_obj = corregir_asistencia_reserva(
            reserva=reserva,
            nuevo_estado=estado,
            realizado_por=realizado_por,
            motivo=motivo,
            ajustar_credito=ajustar_credito
        )
        if not ok:
            return Response({'detail': msg}, status=400)
        return Response(AdminReservaSerializer(res_obj).data)

    @action(detail=True, methods=['post'], url_path='corregir-asistencia')
    def corregir_asistencia(self, request, pk=None):
        return self.asistencia(request, pk=pk)

    @action(detail=True, methods=['post'], url_path='vincular-usuario')
    def vincular_usuario(self, request, pk=None):
        reserva = self.get_object()
        usuario_id = request.data.get('usuario_id')
        if not usuario_id:
            return Response({'detail': 'El id de usuario es requerido.'}, status=400)
            
        try:
            usuario = Usuario.objects.get(id=usuario_id)
        except Usuario.DoesNotExist:
            return Response({'detail': 'Usuario no encontrado.'}, status=404)
            
        # Check if user already has an active reservation on this turno
        if Reserva.objects.filter(turno=reserva.turno, usuario=usuario).exclude(id=reserva.id).exclude(estado__in=['CANCELADA_TIEMPO', 'CANCELADA_TARDIA']).exists():
            return Response({'detail': 'Este usuario ya tiene una reserva activa en este turno.'}, status=400)
            
        with transaction.atomic():
            reserva.usuario = usuario
            reserva.tipo_reserva = 'REGISTRADO'
            reserva.save()
            
            try:
                from plugins.membresias.backend.models import Suscripcion, ReservaMembresia
                if not ReservaMembresia.objects.filter(reserva=reserva).exists():
                    sub = Suscripcion.objects.filter(
                        usuario=usuario,
                        estado='ACTIVO',
                        clases_restantes__gt=0,
                        fecha_vencimiento__gte=reserva.turno.fecha
                    ).order_by('fecha_vencimiento').first()
                    if sub:
                        ReservaMembresia.objects.create(reserva=reserva, suscripcion=sub)
                        sub.clases_restantes -= 1
                        if sub.clases_restantes <= 0:
                            sub.estado = 'AGOTADO'
                        sub.save()
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning(f"Error asociando membresía: {e}")
                
            from backend_core.hooks import registry
            registry.execute('reserva_creada', reserva)
            
        return Response(AdminReservaSerializer(reserva).data)

    def destroy(self, request, *args, **kwargs):
        reserva = self.get_object()
        devolver_credito_param = request.query_params.get('devolver_credito')
        devolver_credito = devolver_credito_param.lower() != 'false' if devolver_credito_param else True
        with transaction.atomic():
            if reserva.estado == 'CONFIRMADA':
                reserva.estado = 'CANCELADA_TIEMPO' if devolver_credito else 'CANCELADA_TARDIA'
                reserva.save()
                
                turno = reserva.turno
                turno.cupo_actual += 1
                turno.save()
                
                from backend_core.hooks import registry
                hook_name = 'reserva_cancelada_a_tiempo' if devolver_credito else 'reserva_cancelada_tardia'
                try:
                    registry.execute(hook_name, reserva)
                except Exception:
                    pass
                try:
                    registry.execute('reserva_cancelada', reserva)
                except Exception:
                    pass
            else:
                reserva.delete()
        return Response(status=204)

class ClaseViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminUser]
    queryset = Clase.objects.all()
    serializer_class = ClaseSerializer

class PlantillaTurnoViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminUser]
    serializer_class = PlantillaTurnoSerializer

    def get_queryset(self):
        return PlantillaTurno.objects.filter(is_active=True)

    def perform_create(self, serializer):
        instance = serializer.save()
        from backend_core.hooks import registry
        registry.execute("after_plantilla_created", self.request.data, instance=instance)
        from .services import generar_turnos_desde_plantillas
        generar_turnos_desde_plantillas()

    def _deduplicate_turnos(self, instance, now):
        from collections import defaultdict
        turnos = Turno.objects.filter(
            clase=instance.clase,
            fecha__gte=now,
            hora_inicio=instance.hora_inicio
        ).prefetch_related('reservas')
        
        by_date = defaultdict(list)
        for t in turnos:
            if t.fecha.isoweekday() == instance.dia_semana:
                by_date[t.fecha].append(t)
                
        for d, t_list in by_date.items():
            if len(t_list) > 1:
                t_list.sort(key=lambda x: x.reservas.exclude(estado__in=['CANCELADA_TIEMPO', 'CANCELADA_TARDIA']).count(), reverse=True)
                primary = t_list[0]
                primary.plantilla = instance
                primary.save()
                
                for duplicate in t_list[1:]:
                    for r in duplicate.reservas.all():
                        if not primary.reservas.filter(usuario=r.usuario).exists():
                            r.turno = primary
                            r.save()
                    duplicate.delete()

    def perform_update(self, serializer):
        old_instance = PlantillaTurno.objects.get(pk=serializer.instance.pk)
        old_dia = old_instance.dia_semana
        old_hora = old_instance.hora_inicio
        old_clase_id = old_instance.clase_id
        
        instance = serializer.save()
        
        import datetime
        from django.utils import timezone
        now = timezone.localdate()
        
        # 1. Update future turnos attached to this plantilla
        future_turnos = Turno.objects.filter(plantilla=instance, fecha__gte=now)
        for t in future_turnos:
            t.clase = instance.clase
            t.hora_inicio = instance.hora_inicio
            t.hora_fin = instance.hora_fin
            
            if old_dia != instance.dia_semana:
                diff = instance.dia_semana - t.fecha.isoweekday()
                t.fecha = t.fecha + datetime.timedelta(days=diff)
            
            t.save()
            
        # 2. Also shift any orphaned turnos from old slot to new slot
        if old_dia != instance.dia_semana or old_hora != instance.hora_inicio or old_clase_id != instance.clase_id:
            old_orphans = Turno.objects.filter(
                plantilla__isnull=True,
                clase_id=old_clase_id,
                fecha__gte=now,
                hora_inicio=old_hora
            )
            for t in old_orphans:
                if t.fecha.isoweekday() == old_dia:
                    t.plantilla = instance
                    t.clase = instance.clase
                    t.hora_inicio = instance.hora_inicio
                    t.hora_fin = instance.hora_fin
                    if old_dia != instance.dia_semana:
                        diff = instance.dia_semana - t.fecha.isoweekday()
                        t.fecha = t.fecha + datetime.timedelta(days=diff)
                    t.save()
        
        # 3. Deduplicate
        self._deduplicate_turnos(instance, now)
            
        from backend_core.hooks import registry
        registry.execute("after_plantilla_updated", self.request.data, instance=instance, old_dia=old_dia, old_hora=old_hora, old_clase_id=old_clase_id)
        from .services import generar_turnos_desde_plantillas
        generar_turnos_desde_plantillas()

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        from django.utils import timezone
        now = timezone.localdate()
        
        # 1. Fire hook to deactivate recurrencias
        from backend_core.hooks import registry
        registry.execute(
            "after_slot_destroyed", 
            {}, 
            clase_id=instance.clase_id, 
            dia_semana=instance.dia_semana, 
            hora_inicio=instance.hora_inicio
        )
        
        # 2. Delete all future turnos linked to this plantilla
        Turno.objects.filter(
            plantilla=instance,
            fecha__gte=now
        ).delete()
        
        # 3. Also delete any orphaned turnos matching this slot
        target_turnos = Turno.objects.filter(
            clase_id=instance.clase_id,
            fecha__gte=now,
            hora_inicio=instance.hora_inicio
        )
        ids_to_delete = [t.id for t in target_turnos if t.fecha.isoweekday() == instance.dia_semana]
        if ids_to_delete:
            Turno.objects.filter(id__in=ids_to_delete).delete()
            
        return super().destroy(request, *args, **kwargs)


class AdminUsuarioViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminUser]
    serializer_class = AdminUsuarioSerializer

    def get_queryset(self):
        qs = Usuario.objects.filter(rol='CLIENTE')
        q = self.request.query_params.get('q', None)
        if q:
            from django.db.models import Q
            qs = qs.filter(Q(nombre__icontains=q) | Q(apellido__icontains=q) | Q(email__icontains=q))
        return qs

    def perform_create(self, serializer):
        user = serializer.save()
        from backend_core.hooks import registry
        registry.execute('post_admin_usuario_save', data=self.request.data, user=user)

    def perform_update(self, serializer):
        user = serializer.save()
        from backend_core.hooks import registry
        registry.execute('post_admin_usuario_save', data=self.request.data, user=user)

    @action(detail=True, methods=['get'])
    def suscripciones(self, request, pk=None):
        usuario = self.get_object()
        from plugins.membresias.backend.models import Suscripcion
        subs = Suscripcion.objects.filter(usuario=usuario).select_related('plan').order_by('-fecha_inicio')
        sub_actual = subs.filter(estado__in=['ACTIVO', 'AGOTADO']).first()
        data = []
        for s in subs:
            data.append({
                'id': str(s.id),
                'plan_id': str(s.plan.id),
                'plan_nombre': s.plan.nombre,
                'cantidad_clases': s.plan.cantidad_clases,
                'fecha_inicio': s.fecha_inicio.isoformat(),
                'fecha_vencimiento': s.fecha_vencimiento.isoformat(),
                'clases_restantes': s.clases_restantes,
                'estado': s.estado,
                'es_actual': bool(sub_actual and s.id == sub_actual.id)
            })
        return Response(data)

    @action(detail=True, methods=['get'])
    def clases(self, request, pk=None):
        usuario = self.get_object()
        from core.services import actualizar_reservas_pasadas_a_tomadas
        actualizar_reservas_pasadas_a_tomadas(usuario=usuario)
        from core.models import Reserva
        from plugins.membresias.backend.models import Suscripcion, ReservaMembresia

        month = request.query_params.get('month')
        year = request.query_params.get('year')
        suscripcion_id = request.query_params.get('suscripcion_id')

        subs = list(Suscripcion.objects.filter(usuario=usuario).select_related('plan').order_by('fecha_inicio'))
        sub_actual = Suscripcion.objects.filter(usuario=usuario, estado__in=['ACTIVO', 'AGOTADO']).order_by('-fecha_inicio').first()

        todas_reservas = list(Reserva.objects.filter(usuario=usuario).select_related('turno__clase').order_by('turno__fecha', 'turno__hora_inicio'))

        # Mapeo de reservas a suscripciones para numerar clases
        reserva_sub_map = {}
        for r in todas_reservas:
            rm = ReservaMembresia.objects.filter(reserva=r).select_related('suscripcion__plan').first()
            if rm:
                reserva_sub_map[r.id] = rm.suscripcion
            else:
                sub_matched = None
                for s in reversed(subs):
                    if s.fecha_inicio <= r.turno.fecha <= s.fecha_vencimiento:
                        sub_matched = s
                        break
                if not sub_matched and subs:
                    for s in reversed(subs):
                        if s.fecha_inicio <= r.turno.fecha:
                            sub_matched = s
                            break
                    if not sub_matched:
                        sub_matched = subs[0]
                reserva_sub_map[r.id] = sub_matched

        # Contabilizar numero_clase cronologicamente dentro de cada plan
        plan_counters = {}
        reserva_info = {}
        for r in todas_reservas:
            sub = reserva_sub_map.get(r.id)
            if sub:
                sub_id_str = str(sub.id)
                current_cnt = plan_counters.get(sub_id_str, 0)
                num_clase = None
                if r.estado in ['TOMADA', 'AUSENTE', 'CONFIRMADA']:
                    current_cnt += 1
                    plan_counters[sub_id_str] = current_cnt
                    num_clase = current_cnt

                es_actual = bool(sub_actual and sub.id == sub_actual.id)
                reserva_info[r.id] = {
                    'suscripcion_id': sub_id_str,
                    'plan_nombre': sub.plan.nombre,
                    'plan_estado': sub.estado,
                    'es_plan_actual': es_actual,
                    'total_clases_plan': sub.plan.cantidad_clases,
                    'numero_clase': num_clase,
                    'plan_fechas': f"{sub.fecha_inicio.strftime('%d/%m/%Y')} al {sub.fecha_vencimiento.strftime('%d/%m/%Y')}",
                    'plan_fecha_inicio': sub.fecha_inicio.isoformat(),
                    'plan_fecha_vencimiento': sub.fecha_vencimiento.isoformat()
                }
            else:
                reserva_info[r.id] = {
                    'suscripcion_id': None,
                    'plan_nombre': 'Sin Plan',
                    'plan_estado': None,
                    'es_plan_actual': False,
                    'total_clases_plan': None,
                    'numero_clase': None,
                    'plan_fechas': '',
                    'plan_fecha_inicio': None,
                    'plan_fecha_vencimiento': None
                }

        # Filtrar segun lo solicitado
        reservas_filtradas = todas_reservas
        if suscripcion_id and suscripcion_id not in ['all', 'todos', '']:
            if suscripcion_id == 'actual':
                if sub_actual:
                    target_id = str(sub_actual.id)
                    reservas_filtradas = [r for r in reservas_filtradas if reserva_info[r.id]['suscripcion_id'] == target_id]
            else:
                reservas_filtradas = [r for r in reservas_filtradas if reserva_info[r.id]['suscripcion_id'] == str(suscripcion_id)]
        elif month and year and str(month) not in ['all', 'todos', ''] and str(year) not in ['all', 'todos', '']:
            reservas_filtradas = [r for r in reservas_filtradas if r.turno.fecha.month == int(month) and r.turno.fecha.year == int(year)]

        # Orden inverso para lista de visualizacion (mas reciente primero)
        reservas_filtradas.sort(key=lambda r: (r.turno.fecha, r.turno.hora_inicio), reverse=True)

        data = []
        for r in reservas_filtradas:
            t = r.turno
            info = reserva_info[r.id]
            data.append({
                'id': str(r.id),
                'turno_id': str(t.id),
                'fecha': t.fecha.isoformat(),
                'hora_inicio': t.hora_inicio.strftime('%H:%M'),
                'hora_fin': t.hora_fin.strftime('%H:%M'),
                'clase_nombre': t.clase.nombre,
                'estado': r.estado,
                'es_recurrente': r.es_recurrente,
                'numero_clase': info['numero_clase'],
                'total_clases_plan': info['total_clases_plan'],
                'suscripcion_id': info['suscripcion_id'],
                'plan_nombre': info['plan_nombre'],
                'plan_estado': info['plan_estado'],
                'es_plan_actual': info['es_plan_actual'],
                'plan_fechas': info['plan_fechas'],
                'plan_fecha_inicio': info['plan_fecha_inicio'],
                'plan_fecha_vencimiento': info['plan_fecha_vencimiento'],
                'modificada_manualmente': bool(r.modificada_manualmente),
                'motivo_modificacion': r.motivo_modificacion or '',
                'modificada_por': r.modificada_por or '',
                'fecha_modificacion': r.fecha_modificacion.isoformat() if r.fecha_modificacion else None,
            })
        return Response(data)

    @action(detail=True, methods=['get'], url_path='logs-movimientos')
    def logs_movimientos(self, request, pk=None):
        usuario = self.get_object()
        from core.models import LogMovimientoClase
        logs = LogMovimientoClase.objects.filter(usuario=usuario).select_related('turno__clase').order_by('-created_at')[:100]
        data = []
        for l in logs:
            t = l.turno
            data.append({
                'id': str(l.id),
                'tipo_movimiento': l.tipo_movimiento,
                'estado_anterior': l.estado_anterior,
                'estado_nuevo': l.estado_nuevo,
                'realizado_por': l.realizado_por,
                'motivo': l.motivo,
                'created_at': l.created_at.isoformat(),
                'reserva_id': str(l.reserva_id) if l.reserva_id else None,
                'turno': {
                    'fecha': t.fecha.isoformat() if t else None,
                    'hora_inicio': t.hora_inicio.strftime('%H:%M') if t else None,
                    'clase_nombre': t.clase.nombre if t and t.clase else None
                } if t else None
            })
        return Response(data)

    @action(detail=True, methods=['post'], url_path='anotar-clase-retroactiva')
    def anotar_clase_retroactiva(self, request, pk=None):
        usuario = self.get_object()
        fecha = request.data.get('fecha')
        hora_inicio = request.data.get('hora_inicio')
        nuevo_estado = request.data.get('nuevo_estado', 'TOMADA')
        motivo = request.data.get('motivo', 'Clase anotada retroactivamente desde administración')
        ajustar_credito = request.data.get('ajustar_credito', True)
        if isinstance(ajustar_credito, str):
            ajustar_credito = ajustar_credito.lower() != 'false'

        if not fecha:
            return Response({'detail': 'La fecha es obligatoria (YYYY-MM-DD).'}, status=400)

        from core.services import corregir_o_registrar_asistencia_retroactiva
        realizado_por = getattr(request.user, 'nombre', '') or getattr(request.user, 'email', '') or 'Administración'
        ok, msg, res_obj = corregir_o_registrar_asistencia_retroactiva(
            usuario=usuario,
            fecha=fecha,
            hora_inicio=hora_inicio,
            nuevo_estado=nuevo_estado,
            realizado_por=realizado_por,
            motivo=motivo,
            ajustar_credito=ajustar_credito
        )
        if not ok:
            return Response({'detail': msg}, status=400)
        return Response({'detail': msg, 'reserva_id': str(res_obj.id)})

    @action(detail=True, methods=['post'], url_path='escanear-ficha')
    def escanear_ficha(self, request, pk=None):
        usuario = self.get_object()
        foto = request.FILES.get('foto')
        if not foto:
            return Response({'detail': 'Debe adjuntar una imagen en el campo foto.'}, status=400)

        foto_bytes = foto.read()
        from plugins.asistente.backend.services.vision_service import extraer_datos_documento_multimodal
        ok, datos, err = extraer_datos_documento_multimodal(foto_bytes)
        if not ok:
            return Response({'detail': f"No se pudo procesar la imagen: {err}"}, status=400)

        tipo_doc = datos.get('tipo_documento', 'OTRO')
        ficha_datos = datos.get('ficha', {})

        return Response({
            'usuario_id': str(usuario.id),
            'usuario_nombre': f"{usuario.nombre} {usuario.apellido}",
            'tipo_documento': tipo_doc,
            'ficha': ficha_datos
        })

    @action(detail=True, methods=['post'], url_path='aplicar-sincronizacion-ficha')
    def aplicar_sincronizacion_ficha(self, request, pk=None):
        usuario = self.get_object()
        clases_o_ciclos = request.data.get('clases') or request.data.get('ciclos')
        if not clases_o_ciclos:
            return Response({'detail': 'No se enviaron clases para sincronizar.'}, status=400)

        from core.services import sincronizar_clases_desde_ficha
        realizado_por = getattr(request.user, 'nombre', '') or 'Administración (Web Ficha)'
        ok, msg, total = sincronizar_clases_desde_ficha(usuario=usuario, ciclos_o_clases=clases_o_ciclos, realizado_por=realizado_por)
        if not ok:
            return Response({'detail': msg}, status=400)

        return Response({'detail': msg, 'total_clases': total})



from django.utils import timezone
from django.utils.dateparse import parse_date

class AdminAgendaView(views.APIView):
    permission_classes = [IsAdminUser]
    
    def get(self, request):
        fecha_str = request.query_params.get('fecha')
        if not fecha_str:
            fecha = timezone.localdate()
        else:
            fecha = parse_date(fecha_str)

        try:
            from plugins.profesores.backend.hooks import sincronizar_profesores_esquema_con_agenda
            sincronizar_profesores_esquema_con_agenda()
        except Exception:
            pass

        turnos = Turno.objects.select_related('clase').prefetch_related('reservas__usuario').filter(fecha=fecha, estado__in=['PROGRAMADO', 'CONFIRMADO', 'COMPLETADO']).order_by('hora_inicio')
        serializer = AdminTurnoSerializer(turnos, many=True)
        return Response(serializer.data)
import json
import os
from django.conf import settings

class ConfiguracionView(views.APIView):
    permission_classes = [IsAdminUser]
    
    def get_config_path(self):
        from django.conf import settings
        env_path = os.environ.get('CLIENT_CONFIG_PATH')
        if env_path and os.path.exists(env_path):
            return env_path
        primary = os.path.join(settings.BASE_DIR, 'config', 'client-config.json')
        if os.path.exists(primary):
            return primary
        fallback = os.path.join(settings.BASE_DIR.parent.parent, 'config_pilates', 'client-config.json')
        if os.path.exists(fallback):
            return fallback
        return primary

    def get(self, request):
        try:
            with open(self.get_config_path(), 'r', encoding='utf-8') as f:
                cfg = json.load(f)
                
            # Garantizar que staff_telefonos exista con la dueña principal como mínimo
            asistente_cfg = cfg.setdefault('plugin_config', {}).setdefault('asistente', {})
            staff_list = asistente_cfg.get('staff_telefonos', [])
            if not staff_list:
                tel_duena = asistente_cfg.get('telefono_duena', '5491157691786')
                nombre_duena = asistente_cfg.get('reglas_operativas', {}).get('nombre_duena', 'Débora Zárate (Deby)')
                asistente_cfg['staff_telefonos'] = [
                    {
                        "id": "staff_deby_1",
                        "nombre": f"{nombre_duena} (Principal)",
                        "telefono": tel_duena,
                        "rol": "DUENA",
                        "activo": True,
                        "recibe_alertas": True,
                        "notas": "Línea oficial de la dueña"
                    }
                ]
            return Response(cfg)
        except Exception as e:
            return Response({'error': str(e)}, status=500)

    def post(self, request):
        try:
            config_path = self.get_config_path()
            with open(config_path, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
                
            new_plugin_config = request.data.get('plugin_config')
            if new_plugin_config:
                cfg['plugin_config'] = new_plugin_config
                
            new_contact_phone = request.data.get('contact_phone')
            if new_contact_phone:
                cfg['contact_phone'] = new_contact_phone

            # Si viene staff_telefonos en la raíz de request.data, actualizarlo en asistente
            if 'staff_telefonos' in request.data:
                cfg.setdefault('plugin_config', {}).setdefault('asistente', {})['staff_telefonos'] = request.data['staff_telefonos']

            # Sincronizar telefono_duena principal con el primer miembro activo del staff
            asistente_cfg = cfg.get('plugin_config', {}).get('asistente', {})
            staff_list = asistente_cfg.get('staff_telefonos', [])
            if staff_list:
                primer_activo = next((s for s in staff_list if s.get('activo', True)), staff_list[0])
                if primer_activo and primer_activo.get('telefono'):
                    asistente_cfg['telefono_duena'] = primer_activo.get('telefono')
                
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)

            # Mantener sincronizado solo con la carpeta de su propia marca (nunca cruzar Pilates <-> Estética)
            try:
                from django.conf import settings
                cid = str(cfg.get('client_id', '')).lower()
                brand_dir = 'config_estetica' if 'estetica' in cid else 'config_pilates'
                backup_config_path = os.path.join(settings.BASE_DIR.parent.parent, brand_dir, 'client-config.json')
                if os.path.exists(backup_config_path) and os.path.abspath(backup_config_path) != os.path.abspath(config_path):
                    with open(backup_config_path, 'w', encoding='utf-8') as f_bak:
                        json.dump(cfg, f_bak, indent=2, ensure_ascii=False)
            except Exception:
                pass
                
            return Response(cfg)
        except Exception as e:
            return Response({'error': str(e)}, status=500)



class AdminBackupDownloadView(views.APIView):
    """
    Endpoint administrativo para descargar una copia de seguridad comprimida
    de toda la base de datos de produccion (JSON.GZ) con un solo clic.
    """
    permission_classes = [IsAdminUser]

    def get(self, request):
        import gzip
        import io
        from django.core.management import call_command
        from django.http import HttpResponse
        from django.utils import timezone

        try:
            buffer = io.StringIO()
            try:
                call_command(
                    'dumpdata',
                    natural_foreign=True,
                    natural_primary=True,
                    exclude=['contenttypes', 'auth.permission'],
                    stdout=buffer
                )
            except Exception:
                # Respaldo granular de aplicaciones del ecosistema FireSeed
                apps_to_dump = [
                    'core', 'membresias', 'pagos', 'recurrencias',
                    'profesores', 'asistente', 'comunicaciones',
                    'fichas_medicas', 'resenas'
                ]
                buffer = io.StringIO()
                call_command(
                    'dumpdata',
                    *apps_to_dump,
                    natural_foreign=True,
                    natural_primary=True,
                    stdout=buffer
                )

            raw_bytes = buffer.getvalue().encode('utf-8')
            compressed_bytes = gzip.compress(raw_bytes)

            timestamp = timezone.now().strftime('%Y-%m-%d_%H%M%S')
            filename = f"backup_violett_{timestamp}.json.gz"

            response = HttpResponse(compressed_bytes, content_type='application/gzip')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            response['Content-Length'] = len(compressed_bytes)
            return response
        except Exception as e:
            return Response(
                {'error': f'Error al generar la copia de seguridad: {str(e)}'},
                status=500
            )
