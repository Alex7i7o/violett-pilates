/* Developed by FireSeed - Fueling Innovation */
import React, { useState, useEffect, useMemo } from 'react';
import { api } from '@/lib/api';
import { toast } from 'sonner';
import { WalletCards, Percent, Plus, Minus, Search, UserPlus } from 'lucide-react';

interface ReglaPaqueteItem {
  id: string;
  cantidad_sesiones: number;
  descuento_porcentaje: string | number;
  is_active?: boolean;
}

interface BilleteraItem {
  id: string;
  usuario: string;
  servicio: string;
  sesiones_totales: number;
  sesiones_restantes: number;
  fecha_compra: string;
  fecha_vencimiento: string;
  estado: 'ACTIVO' | 'AGOTADO' | 'VENCIDO';
  usuario_detalle?: {
    id: string;
    email: string;
    nombre?: string;
    apellido?: string;
  };
  servicio_detalle?: {
    id: string;
    nombre: string;
  };
}

interface PacienteSimple {
  id: string;
  email: string;
  nombre?: string;
  apellido?: string;
}

interface ServicioSimple {
  id: string;
  nombre: string;
  precio_base: string | number;
}

export const ReglasAdmin = () => {
  const [activeTab, setActiveTab] = useState<'billeteras' | 'reglas'>('billeteras');

  // Reglas de Descuento
  const [reglas, setReglas] = useState<ReglaPaqueteItem[]>([]);
  const [loadingReglas, setLoadingReglas] = useState(true);
  const [editing, setEditing] = useState<ReglaPaqueteItem | null>(null);
  const [sesiones, setSesiones] = useState('');
  const [descuento, setDescuento] = useState('');

  // Billeteras Globales
  const [billeteras, setBilleteras] = useState<BilleteraItem[]>([]);
  const [pacientes, setPacientes] = useState<PacienteSimple[]>([]);
  const [servicios, setServicios] = useState<ServicioSimple[]>([]);
  const [loadingBilleteras, setLoadingBilleteras] = useState(true);
  const [estadoFilter, setEstadoFilter] = useState<'TODOS' | 'ACTIVO' | 'AGOTADO' | 'VENCIDO'>('TODOS');
  const [searchBilletera, setSearchBilletera] = useState('');

  // Asignar nuevo paquete
  const [pacienteQuery, setPacienteQuery] = useState('');
  const [assignUsuarioId, setAssignUsuarioId] = useState('');
  const [assignServicioId, setAssignServicioId] = useState('');
  const [assignSesiones, setAssignSesiones] = useState('4');
  const [assigning, setAssigning] = useState(false);

  const fetchReglas = () => {
    setLoadingReglas(true);
    api.get('/reglas-paquetes/')
      .then(res => setReglas(res.data || []))
      .catch(() => toast.error('Error al cargar reglas'))
      .finally(() => setLoadingReglas(false));
  };

  const fetchBilleterasYCatalogos = () => {
    setLoadingBilleteras(true);
    Promise.all([
      api.get('/billeteras/'),
      api.get('/admin/alumnos/').catch(() => ({ data: [] })),
      api.get('/servicios/').catch(() => ({ data: [] })),
    ])
      .then(([resBill, resPac, resSrv]) => {
        setBilleteras(resBill.data || []);
        setPacientes(resPac.data || []);
        setServicios(resSrv.data || []);
      })
      .catch(() => toast.error('Error al cargar billeteras'))
      .finally(() => setLoadingBilleteras(false));
  };

  useEffect(() => {
    fetchReglas();
    fetchBilleterasYCatalogos();
  }, []);

  const kpis = useMemo(() => {
    const activos = billeteras.filter(b => b.estado === 'ACTIVO').length;
    const agotados = billeteras.filter(b => b.estado === 'AGOTADO').length;
    const vencidos = billeteras.filter(b => b.estado === 'VENCIDO').length;
    const sesionesPendientes = billeteras
      .filter(b => b.estado === 'ACTIVO')
      .reduce((acc, b) => acc + Number(b.sesiones_restantes || 0), 0);
    return { total: billeteras.length, activos, agotados, vencidos, sesionesPendientes };
  }, [billeteras]);

  const billeterasFiltradas = useMemo(() => {
    return billeteras.filter(b => {
      if (estadoFilter !== 'TODOS' && b.estado !== estadoFilter) return false;
      if (searchBilletera.trim()) {
        const q = searchBilletera.toLowerCase();
        const nom = `${b.usuario_detalle?.nombre || ''} ${b.usuario_detalle?.apellido || ''}`.toLowerCase();
        const email = (b.usuario_detalle?.email || '').toLowerCase();
        const srv = (b.servicio_detalle?.nombre || '').toLowerCase();
        if (!nom.includes(q) && !email.includes(q) && !srv.includes(q)) return false;
      }
      return true;
    });
  }, [billeteras, estadoFilter, searchBilletera]);

  const pacientesFiltrados = useMemo(() => {
    if (!pacienteQuery.trim()) return pacientes.slice(0, 30);
    const q = pacienteQuery.toLowerCase();
    return pacientes.filter(p =>
      `${p.nombre || ''} ${p.apellido || ''} ${p.email || ''}`.toLowerCase().includes(q)
    );
  }, [pacientes, pacienteQuery]);

  const handleAssignPackage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignUsuarioId || !assignServicioId) {
      toast.error('Seleccioná paciente y tratamiento.');
      return;
    }
    const qty = Math.max(1, parseInt(assignSesiones, 10) || 1);
    setAssigning(true);
    try {
      await api.post('/billeteras/', {
        usuario: assignUsuarioId,
        servicio: assignServicioId,
        sesiones_totales: qty,
        sesiones_restantes: qty,
        estado: 'ACTIVO',
      });
      toast.success(`Paquete de ${qty} sesión(es) asignado exitosamente.`);
      setAssignUsuarioId('');
      setAssignServicioId('');
      setAssignSesiones('4');
      setPacienteQuery('');
      fetchBilleterasYCatalogos();
    } catch {
      toast.error('Error al asignar el paquete.');
    } finally {
      setAssigning(false);
    }
  };

  const handleAdjustSessions = async (bill: BilleteraItem, delta: number) => {
    const nuevas = Math.max(0, Number(bill.sesiones_restantes) + delta);
    try {
      await api.patch(`/billeteras/${bill.id}/`, { sesiones_restantes: nuevas });
      toast.success('Saldo actualizado');
      fetchBilleterasYCatalogos();
    } catch {
      toast.error('No se pudo actualizar el saldo');
    }
  };

  const handleSubmitRegla = async (e: React.FormEvent) => {
    e.preventDefault();
    const data = { cantidad_sesiones: parseInt(sesiones, 10), descuento_porcentaje: parseFloat(descuento) };
    try {
      if (editing) {
        await api.patch(`/reglas-paquetes/${editing.id}/`, data);
        toast.success('Regla actualizada');
      } else {
        await api.post('/reglas-paquetes/', data);
        toast.success('Regla creada');
      }
      setSesiones('');
      setDescuento('');
      setEditing(null);
      fetchReglas();
    } catch {
      toast.error('Error al guardar regla');
    }
  };

  const handleEditRegla = (r: ReglaPaqueteItem) => {
    setEditing(r);
    setSesiones(String(r.cantidad_sesiones));
    setDescuento(String(r.descuento_porcentaje));
  };

  const handleDeleteRegla = async (id: string) => {
    if (!confirm('¿Seguro que deseas eliminar esta regla?')) return;
    try {
      await api.delete(`/reglas-paquetes/${id}/`);
      toast.success('Regla eliminada');
      fetchReglas();
    } catch {
      toast.error('Error al eliminar');
    }
  };

  return (
    <div className="w-full space-y-6 pb-14">
      <div>
        <h1 className="text-3xl font-bold text-primary-main">Paquetes y Billeteras</h1>
        <p className="text-sm text-neutral-500 mt-1">
          Controlá las sesiones acreditadas de tus pacientes y definí los descuentos por cantidad.
        </p>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-2 border-b border-neutral-200 pb-3">
        <button
          type="button"
          onClick={() => setActiveTab('billeteras')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-bold transition-all ${
            activeTab === 'billeteras'
              ? 'bg-primary-main text-white shadow-xs'
              : 'text-neutral-600 hover:bg-neutral-100'
          }`}
        >
          <WalletCards size={16} /> Billeteras de Pacientes ({billeteras.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('reglas')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-bold transition-all ${
            activeTab === 'reglas'
              ? 'bg-primary-main text-white shadow-xs'
              : 'text-neutral-600 hover:bg-neutral-100'
          }`}
        >
          <Percent size={16} /> Reglas de Descuento ({reglas.length})
        </button>
      </div>

      {activeTab === 'billeteras' ? (
        <div className="space-y-6">
          {/* 5 KPIs estilo WordPress */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div className="bg-white p-4 rounded-2xl border border-neutral-200 shadow-2xs text-center">
              <p className="text-2xl font-black text-neutral-900">{kpis.total}</p>
              <p className="text-xs font-semibold text-neutral-500 mt-0.5">Total Paquetes</p>
            </div>
            <div className="bg-white p-4 rounded-2xl border border-emerald-200 shadow-2xs text-center">
              <p className="text-2xl font-black text-emerald-600">{kpis.activos}</p>
              <p className="text-xs font-semibold text-neutral-500 mt-0.5">Activos</p>
            </div>
            <div className="bg-white p-4 rounded-2xl border border-amber-200 shadow-2xs text-center">
              <p className="text-2xl font-black text-amber-600">{kpis.agotados}</p>
              <p className="text-xs font-semibold text-neutral-500 mt-0.5">Agotados</p>
            </div>
            <div className="bg-white p-4 rounded-2xl border border-rose-200 shadow-2xs text-center">
              <p className="text-2xl font-black text-rose-600">{kpis.vencidos}</p>
              <p className="text-xs font-semibold text-neutral-500 mt-0.5">Vencidos</p>
            </div>
            <div className="bg-white p-4 rounded-2xl border border-primary-light shadow-2xs text-center col-span-2 sm:col-span-1">
              <p className="text-2xl font-black text-primary-main">{kpis.sesionesPendientes}</p>
              <p className="text-xs font-semibold text-neutral-500 mt-0.5">Sesiones Pendientes</p>
            </div>
          </div>

          {/* Filtros + Buscador */}
          <div className="bg-white p-4 rounded-2xl border border-neutral-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              {(['TODOS', 'ACTIVO', 'AGOTADO', 'VENCIDO'] as const).map(st => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setEstadoFilter(st)}
                  className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all ${
                    estadoFilter === st
                      ? 'bg-primary-main text-white'
                      : 'bg-neutral-100 text-neutral-600 hover:bg-neutral-200'
                  }`}
                >
                  {st === 'TODOS' ? 'Todos' : st.charAt(0) + st.slice(1).toLowerCase() + 's'}
                </button>
              ))}
            </div>
            <div className="relative sm:w-72">
              <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-neutral-400" />
              <input
                type="text"
                value={searchBilletera}
                onChange={e => setSearchBilletera(e.target.value)}
                placeholder="Buscar paciente o servicio..."
                className="w-full pl-9 pr-3 py-2 rounded-xl border border-neutral-200 text-xs"
              />
            </div>
          </div>

          {/* Tabla Global de Billeteras */}
          <div className="bg-white p-6 rounded-2xl shadow-sm border border-neutral-100">
            {loadingBilleteras ? (
              <p className="text-sm text-neutral-500">Cargando billeteras...</p>
            ) : billeterasFiltradas.length === 0 ? (
              <p className="text-sm text-neutral-500 text-center py-6">
                No hay paquetes que coincidan con el filtro seleccionado.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-neutral-100 text-neutral-500 text-xs uppercase">
                      <th className="pb-3 font-semibold">Paciente</th>
                      <th className="pb-3 font-semibold">Tratamiento</th>
                      <th className="pb-3 font-semibold">Sesiones</th>
                      <th className="pb-3 font-semibold">Compra / Vence</th>
                      <th className="pb-3 font-semibold">Estado</th>
                      <th className="pb-3 font-semibold text-right">Ajustar Saldo</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-neutral-50">
                    {billeterasFiltradas.map(b => {
                      const badge =
                        b.estado === 'ACTIVO'
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                          : b.estado === 'VENCIDO'
                          ? 'bg-rose-50 text-rose-700 border-rose-200'
                          : 'bg-amber-50 text-amber-700 border-amber-200';
                      const nombreCompleto =
                        `${b.usuario_detalle?.nombre || ''} ${b.usuario_detalle?.apellido || ''}`.trim() ||
                        b.usuario_detalle?.email ||
                        'Paciente';
                      return (
                        <tr key={b.id}>
                          <td className="py-3.5 pr-3">
                            <p className="font-bold text-neutral-800">{nombreCompleto}</p>
                            <p className="text-xs text-neutral-400">{b.usuario_detalle?.email}</p>
                          </td>
                          <td className="py-3.5 pr-3 font-medium text-neutral-700">
                            {b.servicio_detalle?.nombre || 'Servicio'}
                          </td>
                          <td className="py-3.5 pr-3 font-mono">
                            <strong className="text-primary-main">{b.sesiones_restantes}</strong> / {b.sesiones_totales}
                          </td>
                          <td className="py-3.5 pr-3 text-xs text-neutral-500 font-mono">
                            <div>{b.fecha_compra}</div>
                            <div className="text-neutral-700 font-semibold">Vence: {b.fecha_vencimiento}</div>
                          </td>
                          <td className="py-3.5 pr-3">
                            <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${badge}`}>
                              {b.estado}
                            </span>
                          </td>
                          <td className="py-3.5">
                            <div className="flex items-center justify-end gap-2">
                              <button
                                type="button"
                                onClick={() => handleAdjustSessions(b, -1)}
                                className="w-7 h-7 rounded-full bg-neutral-100 hover:bg-rose-100 hover:text-rose-600 flex items-center justify-center"
                                title="Restar 1 sesión"
                              >
                                <Minus size={14} />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleAdjustSessions(b, 1)}
                                className="w-7 h-7 rounded-full bg-neutral-100 hover:bg-emerald-100 hover:text-emerald-600 flex items-center justify-center"
                                title="Sumar 1 sesión"
                              >
                                <Plus size={14} />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Formulario Rápido: Asignar Nuevo Paquete */}
          <div className="bg-white p-6 rounded-2xl shadow-sm border border-neutral-100">
            <h2 className="text-lg font-bold text-neutral-800 mb-4 flex items-center gap-2">
              <UserPlus size={18} className="text-primary-main" /> Asignar Nuevo Paquete a Paciente
            </h2>
            <form onSubmit={handleAssignPackage} className="grid grid-cols-1 sm:grid-cols-4 gap-4 items-end">
              <div className="sm:col-span-2 space-y-1.5">
                <label className="block text-xs font-bold uppercase text-neutral-500">Buscar / Elegir Paciente</label>
                <input
                  type="text"
                  placeholder="Filtrar por nombre o email..."
                  value={pacienteQuery}
                  onChange={e => setPacienteQuery(e.target.value)}
                  className="w-full p-2 rounded-xl border border-neutral-200 text-xs"
                />
                <select
                  required
                  value={assignUsuarioId}
                  onChange={e => setAssignUsuarioId(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-neutral-200 text-sm bg-white"
                >
                  <option value="">Seleccionar paciente...</option>
                  {pacientesFiltrados.map(p => (
                    <option key={p.id} value={p.id}>
                      {`${p.nombre || ''} ${p.apellido || ''}`.trim() || p.email} ({p.email})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold uppercase text-neutral-500 mb-1.5">Tratamiento</label>
                <select
                  required
                  value={assignServicioId}
                  onChange={e => setAssignServicioId(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-neutral-200 text-sm bg-white"
                >
                  <option value="">Seleccionar...</option>
                  {servicios.map(s => (
                    <option key={s.id} value={s.id}>
                      {s.nombre} (${Number(s.precio_base).toLocaleString('es-AR')})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold uppercase text-neutral-500 mb-1.5">Sesiones</label>
                <div className="flex gap-2">
                  <input
                    type="number"
                    min="1"
                    required
                    value={assignSesiones}
                    onChange={e => setAssignSesiones(e.target.value)}
                    className="w-20 p-2.5 rounded-xl border border-neutral-200 text-sm text-center font-bold"
                  />
                  <button
                    type="submit"
                    disabled={assigning}
                    className="flex-1 px-4 py-2.5 bg-primary-main text-white text-xs font-bold rounded-xl hover:bg-primary-hover transition-colors disabled:opacity-50"
                  >
                    {assigning ? 'Asignando...' : 'Acreditar'}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Listado Reglas */}
          <div className="bg-white p-6 rounded-2xl shadow-sm border border-neutral-100">
            {loadingReglas ? (
              <p className="text-neutral-500">Cargando...</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left">
                  <thead>
                    <tr className="border-b border-neutral-100 text-neutral-500 text-sm">
                      <th className="pb-3 font-medium">Sesiones</th>
                      <th className="pb-3 font-medium">Descuento (%)</th>
                      <th className="pb-3 font-medium">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-neutral-50">
                    {reglas.map(r => (
                      <tr key={r.id}>
                        <td className="py-4 font-bold text-neutral-800">
                          {r.cantidad_sesiones} {r.cantidad_sesiones === 1 ? 'sesión' : 'sesiones'}
                        </td>
                        <td className="py-4">{parseFloat(String(r.descuento_porcentaje))}%</td>
                        <td className="py-4 flex gap-2">
                          <button
                            onClick={() => handleEditRegla(r)}
                            className="px-4 py-2 bg-neutral-800 text-white text-sm rounded-lg hover:bg-neutral-900 transition"
                          >
                            Modificar
                          </button>
                          <button
                            onClick={() => handleDeleteRegla(r.id)}
                            className="px-4 py-2 bg-rose-500 text-white text-sm rounded-lg hover:bg-rose-600 transition"
                          >
                            Eliminar
                          </button>
                        </td>
                      </tr>
                    ))}
                    {reglas.length === 0 && (
                      <tr>
                        <td colSpan={3} className="py-4 text-neutral-500">
                          No hay reglas configuradas.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Formulario Reglas */}
          <div className="bg-neutral-50 p-6 rounded-2xl shadow-sm border border-neutral-100">
            <h2 className="text-xl font-bold text-neutral-800 mb-4">
              {editing ? 'Modificar Opción' : 'Añadir Nueva Opción de Paquete'}
            </h2>
            <form onSubmit={handleSubmitRegla} className="grid grid-cols-1 sm:grid-cols-2 gap-6 items-end">
              <div>
                <label className="block text-sm text-neutral-600 font-bold mb-2">Cantidad de Sesiones</label>
                <select
                  required
                  value={sesiones}
                  onChange={e => setSesiones(e.target.value)}
                  className="w-full p-3 rounded-xl border border-neutral-200 outline-none focus:border-primary-main bg-white"
                >
                  <option value="">Seleccionar cantidad</option>
                  {[...Array(20)].map((_, i) => (
                    <option key={i + 1} value={i + 1}>
                      {i + 1}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm text-neutral-600 font-bold mb-2">Descuento (%)</label>
                <select
                  required
                  value={descuento}
                  onChange={e => setDescuento(e.target.value)}
                  className="w-full p-3 rounded-xl border border-neutral-200 outline-none focus:border-primary-main bg-white"
                >
                  <option value="">Seleccionar descuento</option>
                  {[0, 5, 10, 15, 20, 25, 30, 40, 50].map(v => (
                    <option key={v} value={v}>
                      {v}%
                    </option>
                  ))}
                </select>
              </div>
              <div className="sm:col-span-2 flex justify-end gap-2 mt-2">
                {editing && (
                  <button
                    type="button"
                    onClick={() => {
                      setEditing(null);
                      setSesiones('');
                      setDescuento('');
                    }}
                    className="px-6 py-3 bg-neutral-200 text-neutral-600 font-bold rounded-xl hover:bg-neutral-300"
                  >
                    Cancelar
                  </button>
                )}
                <button
                  type="submit"
                  className="px-6 py-3 bg-primary-main text-white font-bold rounded-xl hover:bg-primary-hover transition-colors"
                >
                  {editing ? 'Guardar Cambios' : 'Añadir Opción'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
