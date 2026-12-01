import React, { useState, useEffect, useMemo } from 'react';
import { Modal } from '../../../components/ui/Modal';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
import { Button } from '../../../components/ui/Button';
import { api } from '../../../lib/api';
import { deleteAdminAlumno, asignarPlanAlumno, cancelarPlanAlumno, cancelarClasesFuturasAlumno, cancelarReservaAdmin } from '../../../lib/adminApi';
import { toast } from 'sonner';
import { motion, AnimatePresence } from 'framer-motion';
import { Trash2, Plus, Minus, RotateCcw, XCircle, Calendar, AlertTriangle, Pencil, History, Sparkles, CheckCircle2, Camera, Upload, Check } from 'lucide-react';
import { useClientConfig } from '../../../context/ClientConfigContext';

interface EditStudentModalProps {
  isOpen: boolean;
  onClose: () => void;
  alumno: any;
  onUpdate: (shouldClose?: boolean) => void;
  tabGroup?: 'edicion' | 'clases' | 'all';
}

export function EditStudentModal({ isOpen, onClose, alumno: rawAlumno, onUpdate, tabGroup = 'all' }: EditStudentModalProps) {
  const [activeTab, setActiveTab] = useState<'perfil' | 'plan' | 'fijos' | 'asistencia'>(
    tabGroup === 'clases' ? 'asistencia' : 'perfil'
  );
  const [reservas, setReservas] = useState<any[]>([]);
  const [loadingReservas, setLoadingReservas] = useState(false);
  const [selectedMonth, setSelectedMonth] = useState<number>(new Date().getMonth() + 1);
  const [selectedYear, setSelectedYear] = useState<number>(new Date().getFullYear());
  const prevAlumnoRef = React.useRef<any>(null);
  React.useEffect(() => {
    if (rawAlumno) {
      prevAlumnoRef.current = rawAlumno;
    }
  }, [rawAlumno]);
  const alumno = rawAlumno || prevAlumnoRef.current;

  const [loading, setLoading] = useState(false);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);

  // Estados de Corrección de Asistencia y Auditoría de Movimientos
  const [reservaParaCorregir, setReservaParaCorregir] = useState<any>(null);
  const [corregirNuevoEstado, setCorregirNuevoEstado] = useState<string>('TOMADA');
  const [corregirMotivo, setCorregirMotivo] = useState<string>('');
  const [corregirAjustarCredito, setCorregirAjustarCredito] = useState<boolean>(true);
  const [guardandoCorreccion, setGuardandoCorreccion] = useState<boolean>(false);

  const [showLogsModal, setShowLogsModal] = useState<boolean>(false);
  const [logsMovimientos, setLogsMovimientos] = useState<any[]>([]);
  const [loadingLogs, setLoadingLogs] = useState<boolean>(false);

  // Estados para Escaneo y Sincronización de Ficha Física
  const [showFichaModal, setShowFichaModal] = useState<boolean>(false);
  const [archivoFicha, setArchivoFicha] = useState<File | null>(null);
  const [previewUrlFicha, setPreviewUrlFicha] = useState<string | null>(null);
  const [escaneandoFicha, setEscaneandoFicha] = useState<boolean>(false);
  const [fichaPrevia, setFichaPrevia] = useState<any>(null);
  const [aplicandoFicha, setAplicandoFicha] = useState<boolean>(false);

  // Perfil State
  const [nombre, setNombre] = useState('');
  const [email, setEmail] = useState('');
  const [apellido, setApellido] = useState('');
  const [telefono, setTelefono] = useState('');
  const [fechaNacimiento, setFechaNacimiento] = useState('');
  const [sexo, setSexo] = useState('');
  const [contactoEmergencia, setContactoEmergencia] = useState('');
  const [notasMedicas, setNotasMedicas] = useState('');

  // Plan State
  const [planes, setPlanes] = useState<any[]>([]);
  // Estética Wallets
  const config = useClientConfig();
  const isEstetica = config.client_id === 'violett_estetica';
  const [billeteras, setBilleteras] = useState<any[]>([]);
  const [servicios, setServicios] = useState<any[]>([]);
  const [selectedServicio, setSelectedServicio] = useState('');
  const [cantidadToAdd, setCantidadToAdd] = useState(1);

  const [selectedPlanId, setSelectedPlanId] = useState('');
  const [clasesRestantes, setClasesRestantes] = useState<number>(0);
  const [fechaVencimiento, setFechaVencimiento] = useState<string>('');

  // Estados Asignar Plan con créditos iniciales
  const [asignarClases, setAsignarClases] = useState<number>(8);
  const [asignarVencimiento, setAsignarVencimiento] = useState<string>('');
  const [asignarAutoAgendar, setAsignarAutoAgendar] = useState<boolean>(true);

  // Estado Cancelar Plan
  const [showCancelarPlanModal, setShowCancelarPlanModal] = useState<boolean>(false);

  // Estados Liberar Clases Futuras
  const [showLiberarModal, setShowLiberarModal] = useState<boolean>(false);
  const [liberarCantidad, setLiberarCantidad] = useState<number | 'todas'>(4);
  const [liberarDevolverCreditos, setLiberarDevolverCreditos] = useState<boolean>(false);
  const [loadingLiberar, setLoadingLiberar] = useState<boolean>(false);

  // Estados Cancelar Turno Individual
  const [reservaParaCancelar, setReservaParaCancelar] = useState<any | null>(null);
  const [showCancelarReservaModal, setShowCancelarReservaModal] = useState<boolean>(false);
  const [devolverCreditoReserva, setDevolverCreditoReserva] = useState<boolean>(true);
  const [loadingCancelarReserva, setLoadingCancelarReserva] = useState<boolean>(false);

  // Reactivar Plan State
  const [showReactivarModal, setShowReactivarModal] = useState(false);
  const [reactivarPlanId, setReactivarPlanId] = useState('');
  const [reactivarClases, setReactivarClases] = useState<number>(8);
  const [reactivarVencimiento, setReactivarVencimiento] = useState<string>('');
  const [reactivarAutoAgendar, setReactivarAutoAgendar] = useState<boolean>(true);
  
  // Historial de Suscripciones y Filtros de Clases
  const [suscripcionesHistorial, setSuscripcionesHistorial] = useState<any[]>([]);
  const [filtroModo, setFiltroModo] = useState<'plan' | 'mes'>('plan');
  const [selectedSuscripcionId, setSelectedSuscripcionId] = useState<string>('actual');
  const [loadingReactivar, setLoadingReactivar] = useState(false);
  
  // Recurrencias State
  const [recurrencias, setRecurrencias] = useState<any[]>([]);
  const [clases, setClases] = useState<any[]>([]);
  const [plantillas, setPlantillas] = useState<any[]>([]);
  const [newRecClase, setNewRecClase] = useState('');
  const [newRecDia, setNewRecDia] = useState('1');
  const [newRecHora, setNewRecHora] = useState('09:00');
  const availableHoras = useMemo(() => {
    const horas = plantillas.filter(p => p.clase === newRecClase && p.dia_semana.toString() === newRecDia.toString()).map(p => p.hora_inicio.substring(0, 5)).sort();
    return [...new Set(horas)];
  }, [plantillas, newRecClase, newRecDia]);

  useEffect(() => {
    if (availableHoras.length > 0 && !availableHoras.includes(newRecHora)) {
      setNewRecHora(availableHoras[0]);
    } else if (availableHoras.length === 0) {
      setNewRecHora('');
    }
  }, [availableHoras, newRecHora]);
  const [recurrenciaToDelete, setRecurrenciaToDelete] = useState<number | null>(null);

  useEffect(() => {
    if (alumno && isOpen) {
      setNombre(alumno.nombre || '');
      setEmail(alumno.email || '');
      setApellido(alumno.apellido || '');
      setTelefono(alumno.telefono || '');
      setFechaNacimiento(alumno.fecha_nacimiento || '');
      setSexo(alumno.sexo || '');
      setContactoEmergencia(alumno.contacto_emergencia || '');
      setNotasMedicas(alumno.notas_medicas || '');
      if (isEstetica && alumno.id) {
        api.get('/billeteras/').then(res => {
          setBilleteras(res.data.filter((b: any) => b.usuario === alumno.id));
        }).catch(console.error);
        api.get('/servicios/').then(res => setServicios(res.data)).catch(console.error);
      }

      
      const planActivo = alumno.plan_activo;
      if (planActivo) {
        setClasesRestantes(planActivo.clases_restantes);
        setFechaVencimiento(planActivo.fecha_vencimiento || '');
      } else {
        setClasesRestantes(0);
        setFechaVencimiento('');
      }

      fetchPlanes();
      fetchRecurrencias();
      fetchPlantillas();
      fetchClases();
      fetchSuscripcionesHistorial();
      setActiveTab(tabGroup === 'clases' ? 'asistencia' : 'perfil');
    }
  }, [alumno, isOpen]);

  const fetchPlanes = async () => {
    try {
      const res = await api.get('/admin/planes/');
      setPlanes(res.data);
    } catch (e) {
      console.error(e);
    }
  };

  const fetchPlantillas = async () => {
    try {
      const res = await api.get('/admin/plantillas/');
      setPlantillas(res.data);
    } catch(e) { console.error(e); }
  };

  const fetchClases = async () => {
    try {
      const res = await api.get('/admin/clases/');
      setClases(res.data);
      if (res.data.length > 0) setNewRecClase(res.data[0].id);
    } catch (e) {
      console.error(e);
    }
  };

  const fetchRecurrencias = async () => {
    try {
      const res = await api.get(`/admin/alumnos/${alumno.id}/recurrencias/`);
      setRecurrencias(res.data);
    } catch (e) {
      console.error(e);
    }
  };

  const fetchSuscripcionesHistorial = async () => {
    if (!alumno?.id || isEstetica) return;
    try {
      const res = await api.get(`/admin/alumnos/${alumno.id}/suscripciones/`);
      const subs = res.data || [];
      setSuscripcionesHistorial(subs);
      if (subs.length > 0) {
        const actual = subs.find((s: any) => s.es_actual);
        setSelectedSuscripcionId(actual ? actual.id : subs[0].id);
        setFiltroModo('plan');
      } else {
        setFiltroModo('mes');
      }
    } catch (e) {
      console.error(e);
    }
  };

  const fetchAlumnoReservas = async () => {
    if (!alumno?.id) return;
    try {
      setLoadingReservas(true);
      let url = `/admin/alumnos/${alumno.id}/clases/`;
      if (filtroModo === 'plan') {
        url += `?suscripcion_id=${selectedSuscripcionId}`;
      } else {
        url += `?month=${selectedMonth}&year=${selectedYear}`;
      }
      const res = await api.get(url);
      setReservas(res.data || []);
    } catch (e) {
      console.error(e);
    } finally {
      setLoadingReservas(false);
    }
  };

  useEffect(() => {
    if (alumno?.id && isOpen) {
      fetchAlumnoReservas();
    }
  }, [alumno?.id, isOpen, filtroModo, selectedSuscripcionId, selectedMonth, selectedYear]);

  const fetchLogsMovimientos = async () => {
    if (!alumno?.id) return;
    setLoadingLogs(true);
    try {
      const res = await api.get(`/admin/alumnos/${alumno.id}/logs-movimientos/`);
      setLogsMovimientos(res.data || []);
    } catch (err) {
      console.error("Error al cargar logs", err);
    } finally {
      setLoadingLogs(false);
    }
  };

  const handleEscanearFicha = async () => {
    if (!archivoFicha || !alumno?.id) return;
    try {
      setEscaneandoFicha(true);
      const formData = new FormData();
      formData.append('foto', archivoFicha);
      const res = await api.post(`/admin/alumnos/${alumno.id}/escanear-ficha/`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      setFichaPrevia(res.data?.ficha || null);
      toast.success("Ficha leída con éxito. Revisá las clases y confirmá.");
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "Error al escanear la ficha.");
    } finally {
      setEscaneandoFicha(false);
    }
  };

  const handleAplicarFicha = async () => {
    if (!fichaPrevia || !alumno?.id) return;
    try {
      setAplicandoFicha(true);
      const res = await api.post(`/admin/alumnos/${alumno.id}/aplicar-sincronizacion-ficha/`, {
        ciclos: fichaPrevia.ciclos || []
      });
      toast.success(`✦ ${res.data?.detail || 'Ficha sincronizada exitosamente'}`);
      setShowFichaModal(false);
      setFichaPrevia(null);
      setArchivoFicha(null);
      setPreviewUrlFicha(null);
      fetchAlumnoReservas();
      onUpdate();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "Error al aplicar sincronización.");
    } finally {
      setAplicandoFicha(false);
    }
  };

  const handleGuardarCorreccion = async () => {
    if (!reservaParaCorregir) return;
    try {
      setGuardandoCorreccion(true);
      await api.post(`/admin/reservas/${reservaParaCorregir.id}/corregir-asistencia/`, {
        nuevo_estado: corregirNuevoEstado,
        motivo: corregirMotivo.trim() || `Corrección manual de estado a ${corregirNuevoEstado}`,
        ajustar_credito: corregirAjustarCredito
      });
      toast.success("Asistencia corregida y registrada con éxito");
      setReservaParaCorregir(null);
      fetchAlumnoReservas();
      onUpdate();
    } catch (e: any) {
      toast.error(e.response?.data?.detail || "Error al corregir asistencia");
    } finally {
      setGuardandoCorreccion(false);
    }
  };

  const handleUpdateReservaStatus = async (reservaId: string, nuevoEstado: string) => {
    try {
      await api.post(`/admin/reservas/${reservaId}/corregir-asistencia/`, {
        nuevo_estado: nuevoEstado,
        motivo: `Actualización rápida desde panel (${nuevoEstado})`,
        ajustar_credito: true
      });
      toast.success('Asistencia actualizada');
      fetchAlumnoReservas();
      onUpdate();
    } catch (e: any) {
      toast.error(e.response?.data?.detail || 'Error al actualizar asistencia');
    }
  };

  const handleDeleteAlumno = async () => {
    try {
      setLoading(true);
      await deleteAdminAlumno(alumno.id);
      toast.success(isEstetica ? "Paciente eliminado" : "Alumna eliminada");
      setShowDeleteConfirm(false);
      onClose();
      onUpdate();
    } catch(e) {
      toast.error("Error al eliminar");
    } finally {
      setLoading(false);
    }
  };

  const handleUpdatePerfil = async () => {
    setLoading(true);
    try {
      await api.patch(`/admin/alumnos/${alumno.id}/`, {
        nombre,
        apellido,
        telefono,
        email,
        fecha_nacimiento: fechaNacimiento || null,
        sexo: sexo || '',
        contacto_emergencia: contactoEmergencia,
        notas_medicas: notasMedicas
      });
      toast.success('Perfil actualizado');
      onUpdate();
    } catch (e) {
      toast.error('Error al actualizar perfil');
    } finally {
      setLoading(false);
    }
  };

  const handleAddBilletera = async () => {
    if (!alumno?.id || !selectedServicio) {
      toast.error('Seleccioná un servicio para acreditar sesiones.');
      return;
    }
    const sesiones = Math.max(1, Number(cantidadToAdd) || 1);
    setLoading(true);
    try {
      await api.post('/billeteras/', {
        usuario: alumno.id,
        servicio: selectedServicio,
        sesiones_totales: sesiones,
        sesiones_restantes: sesiones,
        estado: 'ACTIVO',
      });
      toast.success(`Se acreditaron ${sesiones} sesión(es) en la billetera.`);
      setSelectedServicio('');
      setCantidadToAdd(1);
      const res = await api.get(`/billeteras/?usuario=${alumno.id}`);
      setBilleteras(res.data || []);
      onUpdate(false);
    } catch (e: any) {
      toast.error(e.response?.data?.detail || 'Error al acreditar sesiones');
    } finally {
      setLoading(false);
    }
  };

  const handleUpdateBilletera = async (billeteraId: string, sesionesActuales: number, delta: number) => {
    const nuevasSesiones = Math.max(0, Number(sesionesActuales) + delta);
    try {
      await api.patch(`/billeteras/${billeteraId}/`, {
        sesiones_restantes: nuevasSesiones,
      });
      const res = await api.get(`/billeteras/?usuario=${alumno.id}`);
      setBilleteras(res.data || []);
      toast.success('Saldo de sesiones actualizado');
      onUpdate(false);
    } catch (e: any) {
      toast.error(e.response?.data?.detail || 'Error al actualizar sesiones');
    }
  };

  const handleReactivarPlanSubmit = async () => {
    if (!alumno?.id) return;
    setLoadingReactivar(true);
    try {
      const res = await api.post(`/admin/alumnos/${alumno.id}/reactivar-plan/`, {
        plan_id: reactivarPlanId || undefined,
        clases: reactivarClases,
        fecha_vencimiento: reactivarVencimiento || undefined,
        auto_agendar: reactivarAutoAgendar
      });
      const { clases_cargadas, clases_agendadas, plan_nombre } = res.data;
      toast.success(`¡Plan "${plan_nombre}" reactivado! Se cargaron ${clases_cargadas} créditos y se agendaron automáticamente ${clases_agendadas} clases fijas.`);
      setShowReactivarModal(false);
      onUpdate();
      onClose();
    } catch (e: any) {
      console.error(e);
      toast.error(e.response?.data?.detail || 'Error al reactivar el plan');
    } finally {
      setLoadingReactivar(false);
    }
  };

  const handleAsignarPlan = async () => {
    if (!selectedPlanId) return toast.error('Seleccione un plan');
    setLoading(true);
    try {
      const res = await asignarPlanAlumno(alumno.id, {
        plan_id: selectedPlanId,
        clases: asignarClases,
        fecha_vencimiento: asignarVencimiento || undefined,
        auto_agendar: asignarAutoAgendar
      });
      const { clases_cargadas, clases_agendadas } = res.data;
      toast.success(`¡Plan asignado! Se cargaron ${clases_cargadas} créditos y se agendaron ${clases_agendadas} clases.`);
      setSelectedPlanId('');
      onUpdate(false);
      fetchAlumnoReservas();
    } catch (e: any) {
      toast.error(e.response?.data?.detail || 'Error al asignar plan');
    } finally {
      setLoading(false);
    }
  };

  const handleConfirmarCancelarPlan = async () => {
    if (!alumno?.id) return;
    setLoading(true);
    try {
      const res = await cancelarPlanAlumno(alumno.id, true);
      toast.success(res.data?.detail || 'Plan cancelado y clases futuras liberadas');
      setShowCancelarPlanModal(false);
      onUpdate(false);
      fetchAlumnoReservas();
    } catch (e: any) {
      toast.error(e.response?.data?.detail || 'Error al cancelar plan');
    } finally {
      setLoading(false);
    }
  };

  const handleConfirmarLiberarClases = async () => {
    if (!alumno?.id) return;
    setLoadingLiberar(true);
    try {
      const res = await cancelarClasesFuturasAlumno(alumno.id, {
        cantidad: typeof liberarCantidad === 'number' ? liberarCantidad : undefined,
        devolver_creditos: liberarDevolverCreditos
      });
      toast.success(res.data?.detail || 'Clases liberadas correctamente');
      setShowLiberarModal(false);
      onUpdate(false);
      fetchAlumnoReservas();
    } catch (e: any) {
      toast.error(e.response?.data?.detail || 'Error al liberar clases');
    } finally {
      setLoadingLiberar(false);
    }
  };

  const handleConfirmarCancelarReserva = async () => {
    if (!reservaParaCancelar?.id) return;
    setLoadingCancelarReserva(true);
    try {
      await cancelarReservaAdmin(reservaParaCancelar.id, devolverCreditoReserva);
      toast.success('Turno cancelado y camilla liberada');
      setShowCancelarReservaModal(false);
      setReservaParaCancelar(null);
      fetchAlumnoReservas();
      onUpdate(false);
    } catch (e: any) {
      toast.error('Error al cancelar turno');
    } finally {
      setLoadingCancelarReserva(false);
    }
  };

  const handleUpdateClases = async () => {
    const planActivo = alumno.plan_activo;
    if (!planActivo) return;
    setLoading(true);
    try {
      await api.patch(`/admin/suscripciones/${planActivo.id}/`, {
        clases_restantes: clasesRestantes
      });
      toast.success('Clases actualizadas');
      onUpdate();
    } catch (e) {
      toast.error('Error al actualizar clases');
    } finally {
      setLoading(false);
    }
  };

  const handleAddRecurrencia = async () => {
    setLoading(true);
    try {
      await api.post(`/admin/alumnos/${alumno.id}/recurrencias/`, {
        clase_id: newRecClase,
        dia_semana: parseInt(newRecDia),
        hora_inicio: newRecHora
      });
      toast.success('Horario fijo asignado');
      fetchRecurrencias();
      fetchPlantillas();
    } catch (e: any) {
      toast.error(e.response?.data?.detail || 'Error al asignar');
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteRecurrencia = async (id: string) => {
    
    try {
      await api.delete(`/admin/alumnos/${alumno.id}/recurrencias/${id}/`);
      toast.success('Horario eliminado');
      fetchRecurrencias();
      fetchPlantillas();
    } catch (e) {
      toast.error('Error al eliminar');
    }
  };

  const getDiaName = (num: number) => {
    const d = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo'];
    return d[num - 1] || '';
  };

  if (!alumno) return null;

  const modalTitle = tabGroup === 'clases'
    ? `Horarios y Clases • ${alumno.nombre} ${alumno.apellido || ''}`
    : (isEstetica ? `Editar Paciente • ${alumno.nombre} ${alumno.apellido || ''}` : `Editar Alumna • ${alumno.nombre} ${alumno.apellido || ''}`);

  return (
    <Modal isOpen={isOpen} onClose={onClose} title={modalTitle}>
      <div className="flex border-b mb-4">
        {tabGroup !== 'clases' && (
          <>
            <button 
              className={`flex-1 py-2 text-xs sm:text-sm font-semibold border-b-2 transition-colors ${activeTab === 'perfil' ? 'border-primary-main text-primary-main' : 'border-transparent text-muted'}`}
              onClick={() => setActiveTab('perfil')}
            >Perfil</button>
            <button 
              className={`flex-1 py-2 text-xs sm:text-sm font-semibold border-b-2 transition-colors ${activeTab === 'plan' ? 'border-primary-main text-primary-main' : 'border-transparent text-muted'}`}
              onClick={() => setActiveTab('plan')}
            >{isEstetica ? 'Billeteras' : 'Plan'}</button>
          </>
        )}
        {tabGroup !== 'edicion' && (
          <>
            <button 
              className={`flex-1 py-2 text-xs sm:text-sm font-semibold border-b-2 transition-colors ${activeTab === 'fijos' ? 'border-primary-main text-primary-main' : 'border-transparent text-muted'}`}
              onClick={() => setActiveTab('fijos')}
            >Horarios Fijos</button>
            <button 
              className={`flex-1 py-2 text-xs sm:text-sm font-semibold border-b-2 transition-colors ${activeTab === 'asistencia' ? 'border-primary-main text-primary-main' : 'border-transparent text-muted'}`}
              onClick={() => setActiveTab('asistencia')}
            >Clases / Asistencia</button>
          </>
        )}
      </div>

      <div className="space-y-4 max-h-[60vh] overflow-y-auto px-1">
        {activeTab === 'perfil' && (
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1">Nombre</label>
              <input type="text" value={nombre} onChange={e => setNombre(e.target.value)} className="w-full p-2 border rounded-lg" />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Apellido</label>
              <input type="text" value={apellido} onChange={e => setApellido(e.target.value)} className="w-full p-2 border rounded-lg" />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Teléfono</label>
              <input type="text" value={telefono} onChange={e => setTelefono(e.target.value)} className="w-full p-2 border rounded-lg" />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium mb-1">Fecha Nacimiento</label>
                <input 
                  type="date" 
                  value={fechaNacimiento} 
                  onChange={e => setFechaNacimiento(e.target.value)} 
                  className="w-full p-2 border rounded-lg bg-white" 
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Sexo</label>
                <select 
                  value={sexo} 
                  onChange={e => setSexo(e.target.value)} 
                  className="w-full p-2 border rounded-lg bg-white"
                >
                  <option value="">Seleccionar...</option>
                  <option value="F">Femenino</option>
                  <option value="M">Masculino</option>
                  <option value="O">Otro</option>
                  <option value="N">Prefiero no decirlo</option>
                </select>
              </div>
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Email</label>
              <input 
                type="email" 
                value={email} 
                onChange={e => setEmail(e.target.value.toLowerCase())} 
                className="w-full p-2 border rounded-lg" 
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Contacto de Emergencia</label>
              <input 
                type="text" 
                maxLength={100}
                value={contactoEmergencia} 
                onChange={e => setContactoEmergencia(e.target.value)} 
                placeholder="Ej: Mamá (1145...)"
                className="w-full p-2 border rounded-lg" 
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Notas Médicas / Lesiones</label>
              <textarea 
                rows={2}
                value={notasMedicas} 
                onChange={e => setNotasMedicas(e.target.value)} 
                placeholder="Lesiones, afecciones o detalles de salud..."
                className="w-full p-2 border rounded-lg" 
              />
            </div>
              <div className="flex gap-2">
                <Button onClick={handleUpdatePerfil} disabled={loading} className="flex-1">Guardar Perfil</Button>
                <Button onClick={() => setShowDeleteConfirm(true)} variant="outline" className="text-red-500 border-red-200 hover:bg-red-50 hover:text-red-600 px-3 transition-colors" title={isEstetica ? "Eliminar Paciente" : "Eliminar Alumno"}>
                  <Trash2 size={20} />
                </Button>
              </div>
          </div>
        )}

        
          {activeTab === 'plan' && isEstetica && (
              <div className="space-y-6">
                <h3 className="font-bold text-lg text-neutral-800">Billeteras (Créditos)</h3>
                
                <div className="bg-neutral-50 p-4 rounded-xl border border-neutral-200 flex gap-2 items-end">
                  <div className="flex-1">
                    <label className="block text-xs font-medium text-neutral-600 mb-1">Servicio a acreditar</label>
                    <select value={selectedServicio} onChange={e => setSelectedServicio(e.target.value)} className="w-full p-2 border rounded-lg">
                      <option value="">Seleccionar...</option>
                      {servicios.map(s => <option key={s.id} value={s.id}>{s.nombre}</option>)}
                    </select>
                  </div>
                  <div className="w-24">
                    <label className="block text-xs font-medium text-neutral-600 mb-1">Sesiones</label>
                    <input type="number" min={1} value={cantidadToAdd} onChange={e => setCantidadToAdd(parseInt(e.target.value)||1)} className="w-full p-2 border rounded-lg" />
                  </div>
                  <Button onClick={handleAddBilletera} className="shrink-0 h-[38px] px-4">Acreditar</Button>
                </div>

                <div className="space-y-3">
                  {billeteras.map(bill => {
                    const servicio = servicios.find(s => s.id === bill.servicio)?.nombre || 'Servicio borrado';
                    return (
                      <div key={bill.id} className="flex items-center justify-between p-3 rounded-lg border border-neutral-100 bg-white shadow-sm">
                        <div>
                          <p className="font-semibold text-neutral-800">{servicio}</p>
                          <p className="text-xs text-neutral-500">Vence: {bill.fecha_vencimiento} • {bill.estado}</p>
                        </div>
                        <div className="flex items-center gap-3">
                          <button onClick={() => handleUpdateBilletera(bill.id, bill.sesiones_restantes, -1)} className="w-8 h-8 rounded-full bg-neutral-100 flex items-center justify-center hover:bg-red-100 hover:text-red-600 transition-colors"><Minus size={16} /></button>
                          <span className="font-bold text-lg min-w-[20px] text-center">{bill.sesiones_restantes}</span>
                          <button onClick={() => handleUpdateBilletera(bill.id, bill.sesiones_restantes, 1)} className="w-8 h-8 rounded-full bg-neutral-100 flex items-center justify-center hover:bg-green-100 hover:text-green-600 transition-colors"><Plus size={16} /></button>
                        </div>
                      </div>
                    )
                  })}
                  {billeteras.length === 0 && <p className="text-center text-sm text-neutral-500">No tiene billeteras activas.</p>}
                </div>
              </div>
          )}
          {activeTab === 'plan' && !isEstetica && (
          <div className="space-y-6">
            <div className="p-4 bg-primary-light/30 rounded-xl space-y-3 border">
              <div className="flex items-center justify-between">
                <h4 className="font-semibold text-primary-main">Asignar Nuevo Plan</h4>
                {selectedPlanId && (
                  <span className="text-[11px] font-bold text-primary-main bg-white px-2 py-0.5 rounded border border-primary-light">
                    {planes.find(p => p.id === selectedPlanId)?.cantidad_clases || 0} clases base
                  </span>
                )}
              </div>
              <p className="text-xs text-muted">Seleccioná el plan y definí cuántos créditos iniciales cargar antes de agendar sus clases.</p>
              
              <select 
                className="w-full p-2.5 border rounded-lg text-sm bg-white" 
                value={selectedPlanId} 
                onChange={e => {
                  const pId = e.target.value;
                  setSelectedPlanId(pId);
                  const p = planes.find(item => item.id === pId);
                  if (p) {
                    setAsignarClases(p.cantidad_clases);
                    const d = new Date();
                    d.setDate(d.getDate() + 30);
                    setAsignarVencimiento(d.toISOString().split('T')[0]);
                  }
                }}
              >
                <option value="">Seleccione un plan...</option>
                {planes.map(p => <option key={p.id} value={p.id}>{p.nombre} ({p.cantidad_clases} clases)</option>)}
              </select>

              {selectedPlanId && (
                <div className="space-y-3 pt-2 border-t border-primary-light/60">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-semibold text-neutral-700 mb-1">
                        Créditos a Cargar
                      </label>
                      <input
                        type="number"
                        min={0}
                        max={100}
                        value={asignarClases}
                        onChange={e => setAsignarClases(parseInt(e.target.value) || 0)}
                        className="w-full p-2 border rounded-lg text-sm bg-white font-bold text-primary-main"
                      />
                      <p className="text-[10px] text-muted mt-0.5">Podés ingresar menos créditos si paga parcial o arranca con saldo.</p>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-neutral-700 mb-1">
                        Fecha de Vencimiento
                      </label>
                      <input
                        type="date"
                        value={asignarVencimiento}
                        onChange={e => setAsignarVencimiento(e.target.value)}
                        className="w-full p-2 border rounded-lg text-sm bg-white"
                      />
                    </div>
                  </div>

                  {recurrencias.length > 0 && (
                    <label className="flex items-start gap-2 p-2.5 bg-white/80 border border-primary-light rounded-lg cursor-pointer">
                      <input
                        type="checkbox"
                        checked={asignarAutoAgendar}
                        onChange={e => setAsignarAutoAgendar(e.target.checked)}
                        className="mt-0.5 rounded text-primary-main focus:ring-primary-main"
                      />
                      <div className="text-xs">
                        <span className="font-semibold text-foreground block">Agendar automáticamente en sus horarios fijos</span>
                        <span className="text-muted text-[11px]">
                          {asignarClases > 0 
                            ? `Ocupará hasta ${asignarClases} turnos futuros en sus horarios fijos descontando de estos créditos.`
                            : 'No se agendarán turnos porque seleccionaste 0 créditos.'}
                        </span>
                      </div>
                    </label>
                  )}

                  <Button onClick={handleAsignarPlan} disabled={loading} className="w-full bg-primary-main hover:bg-primary-hover text-white font-bold py-2.5">
                    Asignar Plan con {asignarClases} créditos
                  </Button>
                </div>
              )}
            </div>

            {alumno.plan_activo ? (
              <div className="p-4 bg-emerald-50 rounded-xl space-y-4 border border-emerald-100">
                <div className="flex items-center justify-between">
                  <h4 className="font-semibold text-emerald-800">Plan Actual: {alumno.plan_activo.plan_nombre}</h4>
                  <span className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full ${
                    alumno.plan_activo.clases_restantes > 0 
                      ? 'bg-emerald-100 text-emerald-800 border border-emerald-200' 
                      : 'bg-amber-100 text-amber-800 border border-amber-200'
                  }`}>
                    {alumno.plan_activo.clases_restantes > 0 ? 'Activo' : 'Clases agendadas (0 créditos)'}
                  </span>
                </div>

                <div className="text-xs text-emerald-800 space-y-2 bg-emerald-100/40 p-3 rounded-lg border border-emerald-200/60">
                  <p><strong>Créditos disponibles para reservar:</strong> {alumno.plan_activo.clases_restantes}</p>
                  <p><strong>Clases tomadas / asistidas:</strong> {alumno.plan_activo.clases_tomadas ?? 0}</p>
                  <div className="flex items-center justify-between">
                    <p><strong>Clases agendadas por tomar:</strong> {alumno.plan_activo.clases_pendientes ?? 0}</p>
                    {Boolean(alumno.plan_activo.clases_pendientes && alumno.plan_activo.clases_pendientes > 0) && (
                      <button
                        type="button"
                        onClick={() => {
                          const p = alumno.plan_activo?.clases_pendientes || 4;
                          setLiberarCantidad(p > 4 ? 4 : p);
                          setLiberarDevolverCreditos(false);
                          setShowLiberarModal(true);
                        }}
                        className="text-[11px] font-bold text-amber-900 bg-amber-100 hover:bg-amber-200 px-2 py-0.5 rounded border border-amber-300 transition-colors shadow-2xs"
                      >
                        Liberar clases...
                      </button>
                    )}
                  </div>
                  <p><strong>Vencimiento:</strong> {alumno.plan_activo.fecha_vencimiento}</p>
                </div>

                {/* BOTONES DE ACCIÓN: REACTIVAR Y CANCELAR PLAN */}
                <div className="pt-2 border-t border-emerald-200/60 space-y-2">
                  <button
                    type="button"
                    onClick={() => {
                      setReactivarPlanId(alumno.plan_activo?.plan_id || (planes[0]?.id || ''));
                      setReactivarClases(alumno.plan_activo?.clases_totales || 8);
                      const d = new Date();
                      d.setDate(d.getDate() + 30);
                      setReactivarVencimiento(d.toISOString().split('T')[0]);
                      setReactivarAutoAgendar(true);
                      setShowReactivarModal(true);
                    }}
                    className="w-full flex items-center justify-center gap-2 bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 text-white font-medium py-2.5 px-4 rounded-lg shadow-sm transition-all text-xs"
                  >
                    <RotateCcw className="w-4 h-4" />
                    <span>Reactivar y Renovar Plan</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setShowCancelarPlanModal(true)}
                    className="w-full flex items-center justify-center gap-2 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 font-medium py-2 px-4 rounded-lg transition-all text-xs"
                  >
                    <XCircle className="w-4 h-4 text-rose-600" />
                    <span>Dar de Baja / Cancelar Plan Actual</span>
                  </button>

                  <p className="text-[10px] text-emerald-800/80 text-center">
                    Podés reactivar para sumar un nuevo mes, o cancelar para darlo de baja y liberar sus turnos agendados.
                  </p>
                </div>

                <div className="pt-2 border-t border-emerald-200/60">
                  <label className="block text-xs font-medium mb-1 text-emerald-900">Modificar Créditos Manualmente</label>
                  <div className="flex gap-2">
                    <input type="number" value={clasesRestantes} onChange={e => setClasesRestantes(parseInt(e.target.value))} className="w-full p-2 border rounded-lg text-sm bg-white" />
                    <Button onClick={handleUpdateClases} disabled={loading} size="sm">Actualizar</Button>
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-4 bg-amber-50 rounded-xl space-y-3 border border-amber-200 text-center">
                <p className="text-sm font-medium text-amber-800">El alumno no tiene un plan activo en este momento.</p>
                <button
                  type="button"
                  onClick={() => {
                    setReactivarPlanId(planes[0]?.id || '');
                    setReactivarClases(planes[0]?.cantidad_clases || 8);
                    const d = new Date();
                    d.setDate(d.getDate() + 30);
                    setReactivarVencimiento(d.toISOString().split('T')[0]);
                    setReactivarAutoAgendar(true);
                    setShowReactivarModal(true);
                  }}
                  className="inline-flex items-center justify-center gap-2 bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium py-2 px-4 rounded-lg shadow-sm transition-all"
                >
                  <RotateCcw className="w-4 h-4" />
                  <span>Activar / Renovar Plan</span>
                </button>
              </div>
            )}
          </div>
        )}

        {activeTab === 'fijos' && (
          <div className="space-y-6">
            <div className="space-y-3">
              <h4 className="font-semibold">Horarios fijos actuales</h4>
              {recurrencias.length === 0 ? <p className="text-sm text-muted">No tiene horarios fijos.</p> : (
                <div className="space-y-2">
                  {recurrencias.map(r => (
                    <div key={r.id} className="flex justify-between items-center p-3 bg-gray-50 border rounded-lg">
                      <div>
                        <p className="font-medium text-sm">{r.clase_nombre}</p>
                        <p className="text-xs text-muted">Todos los {getDiaName(r.dia_semana)} a las {r.hora_inicio} hs</p>
                      </div>
                      <button onClick={() => setRecurrenciaToDelete(r.id)} className="text-red-500 p-2 hover:bg-red-50 rounded-lg">
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="p-4 bg-primary-light/30 rounded-xl space-y-3 border mt-4">
              <h4 className="font-semibold text-primary-main">Agregar nuevo horario fijo</h4>
              <select className="w-full p-2 border rounded-lg text-sm" value={newRecClase} onChange={e => setNewRecClase(e.target.value)}>
                {clases.map(c => <option key={c.id} value={c.id}>{c.nombre}</option>)}
              </select>
              <div className="flex gap-2">
                <select className="w-1/2 p-2 border rounded-lg text-sm" value={newRecDia} onChange={e => setNewRecDia(e.target.value)}>
                  <option value="1">Lunes</option>
                  <option value="2">Martes</option>
                  <option value="3">Miércoles</option>
                  <option value="4">Jueves</option>
                  <option value="5">Viernes</option>
                  <option value="6">Sábado</option>
                  <option value="7">Domingo</option>
                </select>
                <select className="w-1/2 p-2 border rounded-lg text-sm" value={newRecHora} onChange={e => setNewRecHora(e.target.value)} disabled={availableHoras.length === 0}>`n                    {availableHoras.length === 0 && <option value="">Sin horarios disponibles</option>}`n                    {availableHoras.map(h => <option key={h} value={h}>{h} hs</option>)}`n                  </select>
              </div>
              <Button onClick={handleAddRecurrencia} disabled={loading || !newRecClase || !newRecHora} className="w-full">Agregar</Button>
            </div>
          </div>
        )}

        {activeTab === 'asistencia' && (
          <div className="space-y-4">
            {/* Selector Switcher: Por Plan vs Por Mes */}
            <div className="space-y-2">
              <div className="flex bg-slate-100 p-1 rounded-xl">
                <button
                  type="button"
                  onClick={() => setFiltroModo('plan')}
                  className={`flex-1 py-1.5 text-xs font-bold rounded-lg transition-all ${
                    filtroModo === 'plan' ? 'bg-white text-primary-main shadow-xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  ✦ Por Plan de Membresía
                </button>
                <button
                  type="button"
                  onClick={() => setFiltroModo('mes')}
                  className={`flex-1 py-1.5 text-xs font-bold rounded-lg transition-all ${
                    filtroModo === 'mes' ? 'bg-white text-primary-main shadow-xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Por Mes Calendario
                </button>
              </div>

              {filtroModo === 'plan' ? (
                <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-200">
                  <label className="block text-[10px] uppercase font-bold text-slate-500 mb-1">
                    Seleccionar Plan / Ciclo:
                  </label>
                  {suscripcionesHistorial.length === 0 ? (
                    <p className="text-xs text-muted">No se registran planes para este alumno.</p>
                  ) : (
                    <select
                      value={selectedSuscripcionId}
                      onChange={e => setSelectedSuscripcionId(e.target.value)}
                      className="w-full p-2 bg-white border border-slate-300 rounded-lg text-xs font-medium text-slate-800"
                    >
                      <option value="actual">✦ Plan Actual (Vigente / Activo)</option>
                      {suscripcionesHistorial.map(s => (
                        <option key={s.id} value={s.id}>
                          {s.es_actual ? '✦ ' : ''}{s.plan_nombre} ({s.fecha_inicio} al {s.fecha_vencimiento}) • {s.estado}
                        </option>
                      ))}
                      <option value="todas">Todos los planes combinados</option>
                    </select>
                  )}
                </div>
              ) : (
                <div className="flex items-center justify-between gap-2 bg-slate-50 p-2.5 rounded-xl border border-slate-200">
                  <span className="text-xs font-bold text-slate-700 uppercase tracking-wide">Mes a consultar:</span>
                  <div className="flex gap-2">
                    <select 
                      value={selectedMonth} 
                      onChange={e => setSelectedMonth(Number(e.target.value))}
                      className="p-1.5 bg-white border border-slate-300 rounded-lg text-xs font-medium"
                    >
                      {['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'].map((m, idx) => (
                        <option key={idx + 1} value={idx + 1}>{m}</option>
                      ))}
                    </select>
                    <select 
                      value={selectedYear} 
                      onChange={e => setSelectedYear(Number(e.target.value))}
                      className="p-1.5 bg-white border border-slate-300 rounded-lg text-xs font-medium"
                    >
                      {[2025, 2026, 2027].map(y => (
                        <option key={y} value={y}>{y}</option>
                      ))}
                    </select>
                  </div>
                </div>
              )}
            </div>

            {/* Tarjetas Resumen */}
            <div className="grid grid-cols-4 gap-2 text-center">
              <div className="bg-emerald-50 border border-emerald-200 p-2 rounded-xl">
                <div className="text-lg font-bold text-emerald-700">
                  {reservas.filter(r => r.estado === 'TOMADA').length}
                </div>
                <div className="text-[10px] uppercase font-bold text-emerald-600">Asistió</div>
              </div>
              <div className="bg-rose-50 border border-rose-200 p-2 rounded-xl">
                <div className="text-lg font-bold text-rose-700">
                  {reservas.filter(r => r.estado === 'AUSENTE').length}
                </div>
                <div className="text-[10px] uppercase font-bold text-rose-600">Ausente</div>
              </div>
              <div className="bg-sky-50 border border-sky-200 p-2 rounded-xl">
                <div className="text-lg font-bold text-sky-700">
                  {reservas.filter(r => r.estado === 'CONFIRMADA').length}
                </div>
                <div className="text-[10px] uppercase font-bold text-sky-600">Pendiente</div>
              </div>
              <div className="bg-slate-50 border border-slate-200 p-2 rounded-xl">
                <div className="text-lg font-bold text-slate-700">
                  {reservas.filter(r => r.estado.startsWith('CANCELADA')).length}
                </div>
                <div className="text-[10px] uppercase font-bold text-slate-500">Cancelada</div>
              </div>
            </div>

            {/* Banner resumen de clases agendadas y botón para liberar */}
            {reservas.filter(r => r.estado === 'CONFIRMADA').length > 0 && (
              <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl flex items-center justify-between gap-3 text-xs">
                <div className="text-amber-900">
                  <span className="font-bold">{reservas.filter(r => r.estado === 'CONFIRMADA').length} clases agendadas</span> en este mes.
                </div>
                <button
                  type="button"
                  onClick={() => {
                    const cnt = reservas.filter(r => r.estado === 'CONFIRMADA').length;
                    setLiberarCantidad(cnt > 4 ? 4 : cnt);
                    setLiberarDevolverCreditos(false);
                    setShowLiberarModal(true);
                  }}
                  className="text-xs font-bold text-amber-900 bg-amber-200/70 hover:bg-amber-200 px-2.5 py-1 rounded-lg border border-amber-300 transition-colors shrink-0"
                >
                  Liberar clases futuras
                </button>
              </div>
            )}

            {/* Barra de Acciones y Auditoría */}
            <div className="flex items-center justify-between pt-1 gap-2 flex-wrap">
              <span className="text-xs font-bold text-slate-700 tracking-wide uppercase">Listado de Clases:</span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setFichaPrevia(null);
                    setArchivoFicha(null);
                    setPreviewUrlFicha(null);
                    setShowFichaModal(true);
                  }}
                  className="text-xs font-bold text-amber-900 hover:text-amber-950 bg-amber-50 hover:bg-amber-100 border border-amber-200 px-3 py-1 rounded-lg transition-all flex items-center gap-1.5 shadow-2xs"
                  title="Sincronizar historial subiendo una foto de la ficha física en papel"
                >
                  <Camera className="w-3.5 h-3.5 text-amber-700" />
                  <span>Escanear Ficha</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setShowLogsModal(true);
                    fetchLogsMovimientos();
                  }}
                  className="text-xs font-bold text-primary-main hover:text-primary-dark bg-purple-50 hover:bg-purple-100 border border-purple-200 px-3 py-1 rounded-lg transition-all flex items-center gap-1.5 shadow-2xs"
                >
                  <History className="w-3.5 h-3.5" />
                  <span>Auditoría</span>
                </button>
              </div>
            </div>

            {/* Listado de Clases */}
            {loadingReservas ? (
              <p className="text-center py-6 text-xs text-muted">Cargando clases...</p>
            ) : reservas.length === 0 ? (
              <div className="text-center py-8 bg-slate-50 border border-dashed border-slate-200 rounded-xl">
                <p className="text-xs text-muted">No tiene clases ni reservas en este mes.</p>
              </div>
            ) : (
              <div className="space-y-2.5">
                {reservas.map(r => {
                  const formatFecha = (d: string) => {
                    try {
                      const [y, m, day] = d.split('-');
                      const date = new Date(parseInt(y), parseInt(m) - 1, parseInt(day));
                      return new Intl.DateTimeFormat('es-AR', { weekday: 'short', day: 'numeric', month: 'short' }).format(date);
                    } catch (e) {
                      return d;
                    }
                  };

                  const getEstadoBadge = (estado: string) => {
                    switch (estado) {
                      case 'TOMADA':
                        return <span className="bg-emerald-100 text-emerald-800 text-[10px] font-bold px-2 py-0.5 rounded-full uppercase">Asistió</span>;
                      case 'AUSENTE':
                        return <span className="bg-rose-100 text-rose-800 text-[10px] font-bold px-2 py-0.5 rounded-full uppercase">Ausente</span>;
                      case 'CONFIRMADA':
                        return <span className="bg-sky-100 text-sky-800 text-[10px] font-bold px-2 py-0.5 rounded-full uppercase">Pendiente</span>;
                      default:
                        return <span className="bg-slate-100 text-slate-600 text-[10px] font-bold px-2 py-0.5 rounded-full uppercase">Cancelada</span>;
                    }
                  };

                  return (
                    <div key={r.id} className="p-3 bg-white border border-slate-200 rounded-xl flex items-center justify-between shadow-sm gap-2">
                      <div className="space-y-1">
                        {/* Badges de Numero de Clase y Diferenciacion de Plan */}
                        <div className="flex flex-wrap items-center gap-1.5">
                          {r.numero_clase ? (
                            <span className="bg-purple-100 text-purple-900 border border-purple-200 text-[11px] font-bold px-2 py-0.5 rounded-md">
                              Clase {r.numero_clase} de {r.total_clases_plan || 8}
                            </span>
                          ) : r.estado?.startsWith('CANCELADA') ? (
                            <span className="bg-slate-100 text-slate-600 border border-slate-200 text-[10px] font-medium px-2 py-0.5 rounded-md">
                              Cancelada (Crédito liberado)
                            </span>
                          ) : null}

                          {r.es_plan_actual ? (
                            <span className="bg-emerald-50 text-emerald-800 border border-emerald-200 text-[10px] font-semibold px-2 py-0.5 rounded-full flex items-center gap-1">
                              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
                              Plan Actual
                            </span>
                          ) : r.plan_nombre && r.plan_nombre !== 'Sin Plan' ? (
                            <span className="bg-slate-100 text-slate-600 border border-slate-200 text-[10px] font-medium px-2 py-0.5 rounded-full" title={`Plan anterior: ${r.plan_fechas}`}>
                              Plan Anterior ({r.plan_fechas ? r.plan_fechas.split(' ')[0] : 'Previo'})
                            </span>
                          ) : null}

                          <span className="text-[9px] font-bold uppercase px-1.5 py-0.2 rounded bg-slate-100 text-slate-500">
                            {r.es_recurrente ? 'Fija' : 'Puntual'}
                          </span>

                          {r.modificada_manualmente && (
                            <span 
                              className="bg-amber-100/90 text-amber-900 border border-amber-300 text-[10px] font-bold px-2 py-0.5 rounded-md flex items-center gap-1 shadow-2xs"
                              title={`Modificada manualmente por: ${r.modificada_por || 'Administración'}\nMotivo: ${r.motivo_modificacion || 'Sin motivo'}\nFecha: ${r.fecha_modificacion ? new Date(r.fecha_modificacion).toLocaleString() : ''}`}
                            >
                              <Sparkles className="w-2.5 h-2.5 text-amber-600" />
                              ✦ Modificada
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          <p className="text-xs font-bold text-foreground capitalize">{formatFecha(r.fecha)} {r.hora_inicio} hs</p>
                          <span className="text-xs text-primary-main font-medium">• {r.clase_nombre}</span>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        {getEstadoBadge(r.estado)}
                        <div className="flex gap-1 ml-1">
                          {r.estado === 'CONFIRMADA' && (
                            <button 
                              onClick={() => {
                                setReservaParaCancelar(r);
                                setDevolverCreditoReserva(true);
                                setShowCancelarReservaModal(true);
                              }}
                              title="Cancelar este turno y liberar camilla"
                              className="text-[10px] bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 px-2 py-1 rounded-lg font-bold transition-all flex items-center gap-0.5"
                            >
                              <Trash2 className="w-3 h-3" />
                              <span>Cancelar</span>
                            </button>
                          )}
                          {r.estado !== 'TOMADA' && (
                            <button 
                              onClick={() => handleUpdateReservaStatus(r.id, 'TOMADA')} 
                              title="Marcar Asistió"
                              className="text-[10px] bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 px-2 py-1 rounded-lg font-bold transition-all"
                            >
                              ✓
                            </button>
                          )}
                          {r.estado !== 'AUSENTE' && (
                            <button 
                              onClick={() => handleUpdateReservaStatus(r.id, 'AUSENTE')} 
                              title="Marcar Ausente"
                              className="text-[10px] bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 px-2 py-1 rounded-lg font-bold transition-all"
                            >
                              ✕
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              setReservaParaCorregir(r);
                              setCorregirNuevoEstado(r.estado);
                              setCorregirMotivo(r.motivo_modificacion || '');
                              setCorregirAjustarCredito(true);
                            }}
                            title="Corregir asistencia, estado o créditos"
                            className="text-[10px] bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-300 px-2 py-1 rounded-lg font-bold transition-all flex items-center gap-1 ml-0.5"
                          >
                            <Pencil className="w-2.5 h-2.5 text-slate-600" />
                            <span>Corregir</span>
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </div>

      <ConfirmModal
        isOpen={!!recurrenciaToDelete}
        onClose={() => setRecurrenciaToDelete(null)}
        onConfirm={() => {
          if (recurrenciaToDelete) {
            handleDeleteRecurrencia(recurrenciaToDelete);
            setRecurrenciaToDelete(null);
          }
        }}
        title="Eliminar Horario Fijo"
        message="¿Seguro que deseas eliminar este horario fijo para el alumno? Esto cancelará todas sus reservas futuras asociadas a este horario."
        confirmText="Sí, eliminar"
      />

      <ConfirmModal
        isOpen={showDeleteConfirm}
        onClose={() => setShowDeleteConfirm(false)}
        onConfirm={handleDeleteAlumno}
        title={isEstetica ? "Eliminar Paciente" : "Eliminar Alumna"}
        message={isEstetica ? "¿Estás segura de que deseas eliminar este paciente? Esta acción no se puede deshacer y borrará sus billeteras y turnos." : "¿Estás segura de que deseas eliminar esta alumna? Esta acción no se puede deshacer y borrará su plan y turnos."}
        confirmText="Sí, eliminar"
        cancelText="Cancelar"
        isDestructive={true}
      />

      {/* Modal Cancelar Plan Actual */}
      <ConfirmModal
        isOpen={showCancelarPlanModal}
        onClose={() => setShowCancelarPlanModal(false)}
        onConfirm={handleConfirmarCancelarPlan}
        title="Cancelar Plan Actual"
        message={`¿Seguro que deseas cancelar el plan actual de ${alumno.nombre} ${alumno.apellido}? Se dará de baja el plan y se liberarán automáticamente todas sus reservas futuras agendadas.`}
        confirmText="Sí, dar de baja plan y liberar clases"
        cancelText="Volver"
        isDestructive={true}
      />

      {/* Modal Liberar Clases Futuras */}
      <AnimatePresence>
        {showLiberarModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-white rounded-2xl p-6 max-w-md w-full shadow-2xl border border-neutral-100 space-y-4"
            >
              <div className="flex items-center gap-3 text-amber-700">
                <div className="w-10 h-10 rounded-full bg-amber-100 flex items-center justify-center">
                  <Calendar className="w-5 h-5 text-amber-700" />
                </div>
                <div>
                  <h3 className="font-bold text-lg text-neutral-900">Liberar Clases Futuras</h3>
                  <p className="text-xs text-neutral-500">Alumno: {alumno.nombre} {alumno.apellido}</p>
                </div>
              </div>

              <div className="space-y-3 text-sm">
                <p className="text-xs text-neutral-600 leading-relaxed">
                  Podés cancelar las clases agendadas que se generaron de más para liberar las camillas en los horarios fijos.
                </p>

                <div>
                  <label className="block text-xs font-semibold text-neutral-700 mb-1">
                    Cantidad de clases futuras a cancelar
                  </label>
                  <div className="grid grid-cols-2 gap-2 mb-2">
                    <button
                      type="button"
                      onClick={() => setLiberarCantidad(4)}
                      className={`py-2 px-3 rounded-lg border text-xs font-bold transition-all ${
                        liberarCantidad === 4
                          ? 'border-primary-main bg-primary-light/50 text-primary-main'
                          : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      Cancelar 4 clases
                    </button>
                    <button
                      type="button"
                      onClick={() => setLiberarCantidad('todas')}
                      className={`py-2 px-3 rounded-lg border text-xs font-bold transition-all ${
                        liberarCantidad === 'todas'
                          ? 'border-primary-main bg-primary-light/50 text-primary-main'
                          : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      Cancelar todas ({alumno.plan_activo?.clases_pendientes || 'todas'})
                    </button>
                  </div>

                  {liberarCantidad !== 'todas' && (
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-muted">O ingresar cantidad:</span>
                      <input
                        type="number"
                        min={1}
                        max={alumno.plan_activo?.clases_pendientes || 50}
                        value={typeof liberarCantidad === 'number' ? liberarCantidad : 1}
                        onChange={e => setLiberarCantidad(Math.max(1, parseInt(e.target.value) || 1))}
                        className="w-20 p-1.5 border rounded-lg text-xs font-bold"
                      />
                    </div>
                  )}
                </div>

                <label className="flex items-start gap-2.5 p-3 bg-slate-50 border border-slate-200 rounded-xl cursor-pointer">
                  <input
                    type="checkbox"
                    checked={liberarDevolverCreditos}
                    onChange={e => setLiberarDevolverCreditos(e.target.checked)}
                    className="mt-0.5 rounded text-primary-main focus:ring-primary-main"
                  />
                  <div className="text-xs">
                    <span className="font-semibold text-foreground block">Devolver créditos al plan</span>
                    <span className="text-muted text-[11px]">
                      Dejalo desmarcado si estas clases se agendaron por error y querés que solo le queden sus créditos reales.
                    </span>
                  </div>
                </label>
              </div>

              <div className="flex gap-2 pt-2 border-t border-neutral-100">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setShowLiberarModal(false)}
                  disabled={loadingLiberar}
                  className="flex-1"
                >
                  Cancelar
                </Button>
                <Button
                  type="button"
                  onClick={handleConfirmarLiberarClases}
                  disabled={loadingLiberar}
                  className="flex-1 bg-amber-600 hover:bg-amber-700 text-white"
                >
                  {loadingLiberar ? 'Liberando...' : 'Liberar Clases'}
                </Button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Modal Cancelar Turno Individual */}
      <AnimatePresence>
        {showCancelarReservaModal && reservaParaCancelar && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-white rounded-2xl p-6 max-w-md w-full shadow-2xl border border-neutral-100 space-y-4"
            >
              <div className="flex items-center gap-3 text-rose-700">
                <div className="w-10 h-10 rounded-full bg-rose-100 flex items-center justify-center">
                  <Trash2 className="w-5 h-5 text-rose-600" />
                </div>
                <div>
                  <h3 className="font-bold text-lg text-neutral-900">Cancelar Turno</h3>
                  <p className="text-xs text-neutral-500">Alumno: {alumno.nombre} {alumno.apellido}</p>
                </div>
              </div>

              <div className="space-y-3 text-sm">
                <p className="text-xs text-neutral-700 leading-relaxed">
                  ¿Estás segura de cancelar la reserva para el día{' '}
                  <strong>{reservaParaCancelar.fecha} a las {reservaParaCancelar.hora_inicio} hs</strong> ({reservaParaCancelar.clase_nombre})?
                </p>
                <p className="text-xs text-muted">
                  La camilla quedará libre inmediatamente para que otra clienta pueda reservarla.
                </p>

                <label className="flex items-start gap-2.5 p-3 bg-slate-50 border border-slate-200 rounded-xl cursor-pointer">
                  <input
                    type="checkbox"
                    checked={devolverCreditoReserva}
                    onChange={e => setDevolverCreditoReserva(e.target.checked)}
                    className="mt-0.5 rounded text-primary-main focus:ring-primary-main"
                  />
                  <div className="text-xs">
                    <span className="font-semibold text-foreground block">Devolver 1 crédito al plan</span>
                    <span className="text-muted text-[11px]">
                      Desmarcalo si esta clase se había agendado por error y no corresponde sumarle un crédito.
                    </span>
                  </div>
                </label>
              </div>

              <div className="flex gap-2 pt-2 border-t border-neutral-100">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setShowCancelarReservaModal(false);
                    setReservaParaCancelar(null);
                  }}
                  disabled={loadingCancelarReserva}
                  className="flex-1"
                >
                  Volver
                </Button>
                <Button
                  type="button"
                  onClick={handleConfirmarCancelarReserva}
                  disabled={loadingCancelarReserva}
                  className="flex-1 bg-rose-600 hover:bg-rose-700 text-white"
                >
                  {loadingCancelarReserva ? 'Cancelando...' : 'Confirmar Cancelación'}
                </Button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
      {/* Modal de Reactivar / Renovar Plan */}
      <AnimatePresence>
        {showReactivarModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-white rounded-2xl p-6 max-w-md w-full shadow-2xl border border-neutral-100 space-y-4"
            >
              <div className="flex items-center gap-3 text-emerald-700">
                <div className="w-10 h-10 rounded-full bg-emerald-100 flex items-center justify-center">
                  <RotateCcw className="w-5 h-5 text-emerald-600" />
                </div>
                <div>
                  <h3 className="font-bold text-lg text-neutral-900">Reactivar y Renovar Plan</h3>
                  <p className="text-xs text-neutral-500">Alumno: {alumno.nombre} {alumno.apellido}</p>
                </div>
              </div>

              <div className="space-y-3 text-sm">
                <div>
                  <label className="block text-xs font-semibold text-neutral-700 mb-1">Plan a Asignar</label>
                  <select
                    className="w-full p-2.5 border rounded-lg text-sm bg-neutral-50"
                    value={reactivarPlanId}
                    onChange={(e) => {
                      const pId = e.target.value;
                      setReactivarPlanId(pId);
                      const found = planes.find(p => p.id === pId);
                      if (found) setReactivarClases(found.cantidad_clases);
                    }}
                  >
                    {planes.map(p => (
                      <option key={p.id} value={p.id}>{p.nombre} ({p.cantidad_clases} clases)</option>
                    ))}
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-neutral-700 mb-1">Créditos a Cargar</label>
                    <input
                      type="number"
                      min={1}
                      max={100}
                      className="w-full p-2.5 border rounded-lg text-sm"
                      value={reactivarClases}
                      onChange={(e) => setReactivarClases(parseInt(e.target.value) || 0)}
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-neutral-700 mb-1">Nuevo Vencimiento</label>
                    <input
                      type="date"
                      className="w-full p-2.5 border rounded-lg text-sm"
                      value={reactivarVencimiento}
                      onChange={(e) => setReactivarVencimiento(e.target.value)}
                    />
                  </div>
                </div>

                {/* Resumen de Horarios Fijos */}
                <div className="p-3 bg-neutral-50 rounded-xl border border-neutral-200">
                  <p className="text-xs font-semibold text-neutral-700 mb-1.5">Horarios Fijos Asignados:</p>
                  {recurrencias.length === 0 ? (
                    <p className="text-xs text-neutral-500 italic">No tiene horarios fijos configurados.</p>
                  ) : (
                    <div className="space-y-1">
                      {recurrencias.map(r => (
                        <div key={r.id} className="text-xs text-neutral-700 flex items-center justify-between">
                          <span>• {r.clase_nombre}</span>
                          <span className="font-medium text-emerald-700">Todos los {getDiaName(r.dia_semana)} {r.hora_inicio} hs</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Checkbox Auto-agendar */}
                {recurrencias.length > 0 && (
                  <label className="flex items-start gap-2.5 p-2.5 bg-emerald-50/60 border border-emerald-200/80 rounded-lg cursor-pointer">
                    <input
                      type="checkbox"
                      checked={reactivarAutoAgendar}
                      onChange={(e) => setReactivarAutoAgendar(e.target.checked)}
                      className="mt-0.5 rounded text-emerald-600 focus:ring-emerald-500"
                    />
                    <div className="text-xs">
                      <span className="font-semibold text-emerald-900 block">Agendar automáticamente en sus clases fijas</span>
                      <span className="text-emerald-700 text-[11px]">Reserva sus turnos futuros hasta el nuevo vencimiento descontando los créditos.</span>
                    </div>
                  </label>
                )}
              </div>

              <div className="flex gap-2 pt-2 border-t border-neutral-100">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setShowReactivarModal(false)}
                  disabled={loadingReactivar}
                  className="flex-1"
                >
                  Cancelar
                </Button>
                <Button
                  type="button"
                  onClick={handleReactivarPlanSubmit}
                  disabled={loadingReactivar}
                  className="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white"
                >
                  {loadingReactivar ? 'Reactivando...' : 'Confirmar y Reactivar'}
                </Button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
      {/* Modal Corregir Asistencia de Clase */}
      <AnimatePresence>
        {reservaParaCorregir && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-white rounded-2xl p-6 max-w-md w-full shadow-2xl border border-slate-200 space-y-4"
            >
              <div className="flex items-center gap-3 border-b border-slate-100 pb-3">
                <div className="w-10 h-10 rounded-full bg-purple-100 flex items-center justify-center shrink-0">
                  <Pencil className="w-5 h-5 text-primary-main" />
                </div>
                <div>
                  <h3 className="font-bold text-base text-slate-900">Corregir Estado de Clase</h3>
                  <p className="text-xs text-muted">
                    {reservaParaCorregir.fecha} {reservaParaCorregir.hora_inicio} hs • {reservaParaCorregir.clase_nombre}
                  </p>
                </div>
              </div>

              <div className="space-y-3">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Nuevo Estado de Asistencia:
                  </label>
                  <select
                    value={corregirNuevoEstado}
                    onChange={e => setCorregirNuevoEstado(e.target.value)}
                    className="w-full p-2.5 bg-slate-50 border border-slate-300 rounded-xl text-xs font-semibold text-slate-800"
                  >
                    <option value="TOMADA">✓ Asistió (Tomada) - Descuenta 1 clase del plan</option>
                    <option value="CANCELADA_TIEMPO">✗ Cancelada a tiempo - Devuelve 1 clase libre</option>
                    <option value="CANCELADA_TARDIA">✗ Cancelada tardía - No devuelve clase</option>
                    <option value="AUSENTE">✕ Ausente - Consume clase del plan</option>
                    <option value="CONFIRMADA">✦ Pendiente / Agendada por tomar</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Motivo o Justificación del cambio:
                  </label>
                  <textarea
                    rows={2}
                    value={corregirMotivo}
                    onChange={e => setCorregirMotivo(e.target.value)}
                    placeholder="Ej: Se canceló por error y la alumna asistió a clase con normalidad..."
                    className="w-full p-2.5 bg-slate-50 border border-slate-300 rounded-xl text-xs text-slate-800 focus:bg-white focus:outline-primary-main"
                  />
                  <p className="text-[10px] text-muted mt-0.5">
                    Este motivo quedará registrado en los logs de auditoría y visible en el badge de clase modificada.
                  </p>
                </div>

                <div className="bg-purple-50/70 border border-purple-200 p-3 rounded-xl flex items-start gap-2.5">
                  <input
                    type="checkbox"
                    id="chkAjustarCredito"
                    checked={corregirAjustarCredito}
                    onChange={e => setCorregirAjustarCredito(e.target.checked)}
                    className="mt-0.5 rounded text-primary-main focus:ring-primary-main"
                  />
                  <label htmlFor="chkAjustarCredito" className="text-xs text-purple-950 select-none cursor-pointer">
                    <span className="font-bold">Ajustar créditos del plan automáticamente</span>
                    <span className="block text-[11px] text-purple-800/80 mt-0.5">
                      Si se marca como Asistió, descuenta 1 crédito. Si se cancela a tiempo, devuelve 1 crédito.
                    </span>
                  </label>
                </div>
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setReservaParaCorregir(null)}
                  disabled={guardandoCorreccion}
                  className="flex-1 py-2 text-xs font-bold text-slate-600 hover:text-slate-900 border border-slate-200 hover:bg-slate-50 rounded-xl transition-all"
                >
                  Cancelar
                </button>
                <button
                  type="button"
                  onClick={handleGuardarCorreccion}
                  disabled={guardandoCorreccion}
                  className="flex-1 py-2 text-xs font-bold text-white bg-primary-main hover:bg-primary-dark rounded-xl transition-all shadow-md flex items-center justify-center gap-1.5 disabled:opacity-50"
                >
                  {guardandoCorreccion ? 'Guardando...' : 'Guardar Corrección'}
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Modal Historial y Logs de Auditoría */}
      <AnimatePresence>
        {showLogsModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-white rounded-2xl p-6 max-w-xl w-full shadow-2xl border border-slate-200 space-y-4 max-h-[85vh] flex flex-col"
            >
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2.5">
                  <div className="w-9 h-9 rounded-full bg-purple-100 flex items-center justify-center">
                    <History className="w-5 h-5 text-primary-main" />
                  </div>
                  <div>
                    <h3 className="font-bold text-base text-slate-900">Auditoría y Movimientos de Clases</h3>
                    <p className="text-xs text-muted">{alumno.nombre} {alumno.apellido}</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setShowLogsModal(false)}
                  className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors"
                >
                  <XCircle className="w-5 h-5" />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto space-y-2.5 pr-1">
                {loadingLogs ? (
                  <p className="text-center py-8 text-xs text-muted">Cargando registros de auditoría...</p>
                ) : logsMovimientos.length === 0 ? (
                  <div className="text-center py-8 bg-slate-50 border border-dashed border-slate-200 rounded-xl">
                    <p className="text-xs text-muted">No se registran movimientos de clases aún para este alumno.</p>
                  </div>
                ) : (
                  logsMovimientos.map(log => {
                    const formatLogDate = (dStr: string) => {
                      try {
                        const d = new Date(dStr);
                        return d.toLocaleString('es-AR', {
                          day: '2-digit', month: '2-digit', year: 'numeric',
                          hour: '2-digit', minute: '2-digit'
                        });
                      } catch {
                        return dStr;
                      }
                    };

                    const getTipoBadge = (tipo: string) => {
                      switch (tipo) {
                        case 'CORRECCION_ASISTENCIA':
                          return <span className="bg-amber-100 text-amber-800 text-[10px] font-bold px-2 py-0.5 rounded-full">Corrección Asistencia</span>;
                        case 'RESERVA_CREADA':
                          return <span className="bg-emerald-100 text-emerald-800 text-[10px] font-bold px-2 py-0.5 rounded-full">Reserva Creada</span>;
                        case 'RESERVA_CANCELADA':
                          return <span className="bg-rose-100 text-rose-800 text-[10px] font-bold px-2 py-0.5 rounded-full">Cancelación</span>;
                        case 'RESERVA_REPROGRAMADA':
                          return <span className="bg-sky-100 text-sky-800 text-[10px] font-bold px-2 py-0.5 rounded-full">Reprogramación</span>;
                        case 'ALUMNA_ANOTADA_RETROACTIVA':
                          return <span className="bg-purple-100 text-purple-800 text-[10px] font-bold px-2 py-0.5 rounded-full">Anotada Retroactiva</span>;
                        default:
                          return <span className="bg-slate-100 text-slate-700 text-[10px] font-bold px-2 py-0.5 rounded-full">{tipo}</span>;
                      }
                    };

                    return (
                      <div key={log.id} className="p-3 bg-slate-50 border border-slate-200 rounded-xl space-y-1.5 text-xs">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2">
                            {getTipoBadge(log.tipo_movimiento)}
                            <span className="text-[10px] text-muted">{formatLogDate(log.created_at)}</span>
                          </div>
                          <span className="text-[10px] font-semibold text-slate-500 bg-white border border-slate-200 px-2 py-0.5 rounded-md">
                            Por: {log.realizado_por}
                          </span>
                        </div>

                        {log.turno && (
                          <div className="text-[11px] font-medium text-slate-700">
                            Clase: <span className="font-bold text-slate-900">{log.turno.fecha} {log.turno.hora_inicio} hs</span> ({log.turno.clase_nombre || 'Pilates Reformer'})
                          </div>
                        )}

                        <div className="flex items-center gap-1.5 text-[11px]">
                          <span className="text-slate-500">Transición:</span>
                          <span className="font-semibold text-slate-700 bg-slate-200/70 px-1.5 py-0.5 rounded">
                            {log.estado_anterior || 'Inicial'}
                          </span>
                          <span className="text-slate-400">→</span>
                          <span className="font-bold text-primary-main bg-purple-100 px-1.5 py-0.5 rounded">
                            {log.estado_nuevo || 'Actualizado'}
                          </span>
                        </div>

                        {log.motivo && (
                          <div className="bg-white p-2 rounded-lg border border-slate-200/80 text-[11px] text-slate-600 italic">
                            "{log.motivo}"
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>

              <div className="pt-2 border-t border-slate-100 flex justify-end">
                <button
                  type="button"
                  onClick={() => setShowLogsModal(false)}
                  className="px-4 py-2 text-xs font-bold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl transition-colors"
                >
                  Cerrar
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Modal Sincronizar Ficha Física desde Foto */}
      <AnimatePresence>
        {showFichaModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-white rounded-2xl p-6 max-w-xl w-full shadow-2xl border border-slate-200 space-y-4 max-h-[90vh] flex flex-col"
            >
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2.5">
                  <div className="w-9 h-9 rounded-full bg-amber-100 flex items-center justify-center">
                    <Camera className="w-5 h-5 text-amber-700" />
                  </div>
                  <div>
                    <h3 className="font-bold text-base text-slate-900">Sincronizar Ficha Física de Papel</h3>
                    <p className="text-xs text-muted">{alumno.nombre} {alumno.apellido}</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setShowFichaModal(false)}
                  className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors"
                >
                  <XCircle className="w-5 h-5" />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto space-y-3 pr-1">
                {!fichaPrevia ? (
                  <div className="space-y-4">
                    <p className="text-xs text-slate-600 leading-relaxed">
                      Subí una foto de la ficha de asistencia de la alumna. La inteligencia artificial leerá el nombre, los números de clase, fechas, firmas de asistencia y la separación entre abonos para sincronizarla automáticamente.
                    </p>

                    <div className="border-2 border-dashed border-slate-300 hover:border-amber-400 rounded-2xl p-6 text-center bg-slate-50 transition-colors">
                      <input
                        type="file"
                        accept="image/*"
                        id="inputFotoFicha"
                        className="hidden"
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          if (file) {
                            setArchivoFicha(file);
                            setPreviewUrlFicha(URL.createObjectURL(file));
                          }
                        }}
                      />
                      <label htmlFor="inputFotoFicha" className="cursor-pointer block space-y-2">
                        {previewUrlFicha ? (
                          <div className="space-y-2">
                            <img src={previewUrlFicha} alt="Previsualización" className="max-h-48 mx-auto rounded-xl shadow-xs border border-slate-200" />
                            <p className="text-xs font-bold text-amber-900">{archivoFicha?.name}</p>
                            <p className="text-[11px] text-muted">Hacé clic para elegir otra foto</p>
                          </div>
                        ) : (
                          <div className="space-y-2">
                            <Upload className="w-8 h-8 text-slate-400 mx-auto" />
                            <p className="text-xs font-bold text-slate-700">Hacé clic para seleccionar una foto de la ficha</p>
                            <p className="text-[11px] text-muted">Formatos JPG, PNG, WebP</p>
                          </div>
                        )}
                      </label>
                    </div>

                    <div className="flex justify-end gap-2 pt-2">
                      <button
                        type="button"
                        onClick={() => setShowFichaModal(false)}
                        className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-xl transition-all"
                      >
                        Cancelar
                      </button>
                      <button
                        type="button"
                        disabled={!archivoFicha || escaneandoFicha}
                        onClick={handleEscanearFicha}
                        className="px-5 py-2 text-xs font-bold text-white bg-amber-600 hover:bg-amber-700 rounded-xl transition-all shadow-md disabled:opacity-50 flex items-center gap-1.5"
                      >
                        {escaneandoFicha ? 'Leyendo ficha con IA...' : 'Analizar Ficha con IA'}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-3">
                    <div className="bg-emerald-50 border border-emerald-200 p-3 rounded-xl text-xs text-emerald-950 flex items-center justify-between">
                      <div>
                        <span className="font-bold">Lectura completada:</span> Alumna detectada: *{fichaPrevia.nombre_alumna || alumno.nombre}*
                      </div>
                      <span className="text-[10px] font-bold bg-emerald-200/80 text-emerald-900 px-2 py-0.5 rounded-full">
                        {fichaPrevia.ciclos?.reduce((acc: number, c: any) => acc + (c.clases?.length || 0), 0) || 0} clases detectadas
                      </span>
                    </div>

                    {fichaPrevia.ciclos?.map((ciclo: any, cIdx: number) => (
                      <div key={cIdx} className="border border-slate-200 rounded-xl p-3 bg-slate-50 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-bold text-slate-800">
                            {cIdx === 0 && fichaPrevia.ciclos.length > 1 ? '📌 Plan Anterior (Completado)' : '📌 Plan Actual'}
                          </span>
                          <span className="text-[10px] text-muted">{ciclo.clases?.length || 0} clases</span>
                        </div>

                        <div className="space-y-1.5">
                          {ciclo.clases?.map((cl: any, clIdx: number) => (
                            <div key={clIdx} className="flex items-center justify-between bg-white p-2 rounded-lg border border-slate-200 text-xs">
                              <div className="flex items-center gap-2">
                                <span className="w-5 h-5 rounded-full bg-slate-100 flex items-center justify-center text-[10px] font-bold text-slate-700">
                                  {cl.numero_clase}
                                </span>
                                <span className="font-bold text-slate-900">{cl.fecha_original || cl.fecha}</span>
                                <span className="text-[10px] text-slate-400">({cl.fecha})</span>
                              </div>
                              <div className="flex items-center gap-2">
                                <span className="text-[10px] text-muted italic">{cl.detalle_firma || 'Firmada'}</span>
                                <button
                                  type="button"
                                  onClick={() => {
                                    const nextSt = cl.estado === 'TOMADA' ? 'AUSENTE' : 'TOMADA';
                                    const updated = { ...fichaPrevia };
                                    updated.ciclos[cIdx].clases[clIdx].estado = nextSt;
                                    setFichaPrevia(updated);
                                  }}
                                  className={`text-[10px] font-bold px-2 py-0.5 rounded-md cursor-pointer transition-colors ${
                                    cl.estado === 'TOMADA' ? 'bg-emerald-100 text-emerald-800 hover:bg-emerald-200' : 'bg-rose-100 text-rose-800 hover:bg-rose-200'
                                  }`}
                                >
                                  {cl.estado === 'TOMADA' ? '✓ Asistió' : '✕ Ausente'}
                                </button>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}

                    <div className="flex justify-between items-center pt-2 border-t border-slate-100">
                      <button
                        type="button"
                        onClick={() => setFichaPrevia(null)}
                        className="text-xs font-semibold text-slate-600 hover:text-slate-900"
                      >
                        ← Volver a subir foto
                      </button>
                      <button
                        type="button"
                        disabled={aplicandoFicha}
                        onClick={handleAplicarFicha}
                        className="px-5 py-2 text-xs font-bold text-white bg-primary-main hover:bg-primary-dark rounded-xl transition-all shadow-md flex items-center gap-1.5 disabled:opacity-50"
                      >
                        {aplicandoFicha ? 'Sincronizando...' : 'Confirmar y Aplicar a Base de Datos'}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </Modal>
  );
}




