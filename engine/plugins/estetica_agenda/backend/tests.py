# Developed by FireSeed - Fueling Innovation
import datetime
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from core.models import Usuario
from plugins.estetica_servicios.backend.models import ServicioEstetica
from plugins.estetica_paquetes.backend.models import BilleteraCliente
from plugins.estetica_agenda.backend.models import DisponibilidadDia, ReservaEstetica


class EsteticaAgendaTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = Usuario.objects.create(
            email='admin@estetica.com',
            nombre='Admin',
            apellido='Violett',
            rol='ADMIN',
            is_staff=True,
            is_superuser=True
        )
        self.paciente = Usuario.objects.create(
            email='paciente@estetica.com',
            nombre='Lucia',
            apellido='Gomez',
            rol='CLIENTE'
        )
        self.servicio = ServicioEstetica.objects.create(
            nombre='Limpieza Facial Profunda',
            descripcion='Tratamiento facial',
            duracion_minutos=60,
            precio_base=25000,
            is_active=True
        )
        # Configurar disponibilidad todos los días de 09:00 a 13:00
        for dia in range(7):
            DisponibilidadDia.objects.create(
                dia_semana=dia,
                is_active=True,
                hora_apertura=datetime.time(9, 0),
                hora_cierre=datetime.time(13, 0)
            )
        # Usamos +2 días para pruebas que deben cumplir holgadamente la regla de 24hs
        self.en_dos_dias = timezone.localdate() + datetime.timedelta(days=2)

    def test_booking_calculates_hora_fin_and_blocks_slot(self):
        billetera = BilleteraCliente.objects.create(
            usuario=self.paciente,
            servicio=self.servicio,
            sesiones_totales=2,
            sesiones_restantes=1,
            fecha_compra=timezone.localdate(),
            fecha_vencimiento=timezone.localdate() + datetime.timedelta(days=30),
            estado='ACTIVO'
        )
        self.client.force_authenticate(user=self.paciente)

        res = self.client.post('/api/estetica-turnos/', {
            'servicio': str(self.servicio.id),
            'fecha': self.en_dos_dias.isoformat(),
            'hora_inicio': '10:00',
            'hora_fin': '00:00:00'
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['hora_fin'], '11:00:00')

        billetera.refresh_from_db()
        self.assertEqual(billetera.sesiones_restantes, 0)
        self.assertEqual(billetera.estado, 'AGOTADO')

        disp = self.client.get(f'/api/disponibilidad/?fecha={self.en_dos_dias.isoformat()}&servicio_id={self.servicio.id}')
        self.assertEqual(disp.status_code, 200)
        self.assertNotIn('10:00', disp.data)
        self.assertIn('09:00', disp.data)
        self.assertIn('11:00', disp.data)

    def test_expired_wallet_cannot_book_and_auto_marks_vencido(self):
        billetera = BilleteraCliente.objects.create(
            usuario=self.paciente,
            servicio=self.servicio,
            sesiones_totales=5,
            sesiones_restantes=3,
            fecha_compra=timezone.localdate() - datetime.timedelta(days=40),
            fecha_vencimiento=timezone.localdate() - datetime.timedelta(days=10),
            estado='ACTIVO'
        )
        self.client.force_authenticate(user=self.paciente)
        res = self.client.post('/api/estetica-turnos/', {
            'servicio': str(self.servicio.id),
            'fecha': self.en_dos_dias.isoformat(),
            'hora_inicio': '10:00',
        }, format='json')
        self.assertEqual(res.status_code, 400)
        billetera.refresh_from_db()
        self.assertEqual(billetera.estado, 'VENCIDO')

    def test_cancel_refunds_credit_and_reactivates_wallet_over_24h(self):
        billetera = BilleteraCliente.objects.create(
            usuario=self.paciente,
            servicio=self.servicio,
            sesiones_totales=1,
            sesiones_restantes=0,
            fecha_compra=timezone.localdate(),
            fecha_vencimiento=timezone.localdate() + datetime.timedelta(days=30),
            estado='AGOTADO'
        )
        reserva = ReservaEstetica.objects.create(
            usuario=self.paciente,
            servicio=self.servicio,
            fecha=self.en_dos_dias,
            hora_inicio=datetime.time(10, 0),
            hora_fin=datetime.time(11, 0),
            estado='CONFIRMADA'
        )
        self.client.force_authenticate(user=self.paciente)
        res = self.client.post(f'/api/estetica-turnos/{reserva.id}/cancelar/', {'devolver_credito': True}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['credito_devuelto'])

        billetera.refresh_from_db()
        self.assertEqual(billetera.sesiones_restantes, 1)
        self.assertEqual(billetera.estado, 'ACTIVO')

    def test_cancel_and_reschedule_blocked_under_24h_for_client_but_allowed_for_admin(self):
        ahora_local = timezone.localtime(timezone.now())
        en_2h = ahora_local + datetime.timedelta(hours=2)
        reserva = ReservaEstetica.objects.create(
            usuario=self.paciente,
            servicio=self.servicio,
            fecha=en_2h.date(),
            hora_inicio=en_2h.time().replace(second=0, microsecond=0),
            hora_fin=(en_2h + datetime.timedelta(hours=1)).time().replace(second=0, microsecond=0),
            estado='CONFIRMADA'
        )
        self.client.force_authenticate(user=self.paciente)
        res_cancel = self.client.post(f'/api/estetica-turnos/{reserva.id}/cancelar/', {}, format='json')
        self.assertEqual(res_cancel.status_code, 400)

        res_reprog = self.client.post(f'/api/estetica-turnos/{reserva.id}/reprogramar/', {
            'fecha': self.en_dos_dias.isoformat(),
            'hora_inicio': '10:00',
        }, format='json')
        self.assertEqual(res_reprog.status_code, 400)

        # Admin sí puede cancelar sin restricción de 24hs
        self.client.force_authenticate(user=self.admin)
        res_admin = self.client.post(f'/api/estetica-turnos/{reserva.id}/cancelar/', {'devolver_credito': False}, format='json')
        self.assertEqual(res_admin.status_code, 200)

    def test_reschedule_updates_time_and_checks_overlap(self):
        reserva1 = ReservaEstetica.objects.create(
            usuario=self.paciente,
            servicio=self.servicio,
            fecha=self.en_dos_dias,
            hora_inicio=datetime.time(9, 0),
            hora_fin=datetime.time(10, 0),
            estado='CONFIRMADA'
        )
        ReservaEstetica.objects.create(
            usuario=self.admin,
            servicio=self.servicio,
            fecha=self.en_dos_dias,
            hora_inicio=datetime.time(11, 0),
            hora_fin=datetime.time(12, 0),
            estado='CONFIRMADA'
        )
        self.client.force_authenticate(user=self.paciente)

        res_conflict = self.client.post(f'/api/estetica-turnos/{reserva1.id}/reprogramar/', {
            'fecha': self.en_dos_dias.isoformat(),
            'hora_inicio': '11:00'
        }, format='json')
        self.assertEqual(res_conflict.status_code, 400)

        res_ok = self.client.post(f'/api/estetica-turnos/{reserva1.id}/reprogramar/', {
            'fecha': self.en_dos_dias.isoformat(),
            'hora_inicio': '10:00'
        }, format='json')
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.data['hora_inicio'], '10:00:00')
        self.assertEqual(res_ok.data['hora_fin'], '11:00:00')

    def test_past_date_returns_empty_disponibilidad(self):
        ayer = timezone.localdate() - datetime.timedelta(days=1)
        disp = self.client.get(f'/api/disponibilidad/?fecha={ayer.isoformat()}&servicio_id={self.servicio.id}')
        self.assertEqual(disp.status_code, 200)
        self.assertEqual(disp.data, [])

    def test_admin_manual_booking_and_wallet_sync(self):
        self.client.force_authenticate(user=self.admin)

        res = self.client.post('/api/estetica-turnos/', {
            'usuario': str(self.paciente.id),
            'servicio': str(self.servicio.id),
            'fecha': self.en_dos_dias.isoformat(),
            'hora_inicio': '12:00',
            'descontar_credito': False
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(str(res.data['usuario']), str(self.paciente.id))
        self.assertEqual(res.data['hora_fin'], '13:00:00')
