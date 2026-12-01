/* Developed by FireSeed - Fueling Innovation */
import React, { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { toast } from 'sonner';
import { Edit2, Trash2, CheckCircle2, PauseCircle } from 'lucide-react';

interface ServicioEsteticaItem {
  id: string;
  nombre: string;
  descripcion?: string | null;
  precio_base: string | number;
  duracion_minutos: number;
  imagen?: string | null;
  is_active: boolean;
}

export const ServiciosAdmin = () => {
  const [servicios, setServicios] = useState<ServicioEsteticaItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState<ServicioEsteticaItem | null>(null);

  const [nombre, setNombre] = useState('');
  const [descripcion, setDescripcion] = useState('');
  const [precio, setPrecio] = useState('');
  const [duracion, setDuracion] = useState('60');
  const [isActive, setIsActive] = useState(true);
  const [imagen, setImagen] = useState<File | null>(null);

  const fetchServicios = () => {
    api.get('/servicios/')
      .then(res => setServicios(res.data || []))
      .catch(() => toast.error('Error al cargar servicios'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchServicios();
  }, []);

  const resetForm = () => {
    setNombre('');
    setDescripcion('');
    setPrecio('');
    setDuracion('60');
    setIsActive(true);
    setImagen(null);
    setEditing(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const formData = new FormData();
      formData.append('nombre', nombre.trim());
      formData.append('descripcion', descripcion.trim());
      formData.append('precio_base', String(parseFloat(precio) || 0));
      formData.append('duracion_minutos', String(parseInt(duracion, 10) || 60));
      formData.append('is_active', String(isActive));
      if (imagen) {
        formData.append('imagen', imagen);
      }

      if (editing) {
        await api.patch(`/servicios/${editing.id}/`, formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        toast.success('Servicio actualizado');
      } else {
        await api.post('/servicios/', formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        toast.success('Servicio creado');
      }
      resetForm();
      fetchServicios();
    } catch {
      toast.error('Error al guardar servicio');
    } finally {
      setSaving(false);
    }
  };

  const handleEdit = (s: ServicioEsteticaItem) => {
    setEditing(s);
    setNombre(s.nombre);
    setDescripcion(s.descripcion || '');
    setPrecio(String(s.precio_base));
    setDuracion(String(s.duracion_minutos));
    setIsActive(s.is_active !== false);
    setImagen(null);
  };

  const handleToggleActive = async (s: ServicioEsteticaItem) => {
    try {
      await api.patch(`/servicios/${s.id}/`, { is_active: !s.is_active });
      toast.success(s.is_active ? 'Servicio pausado' : 'Servicio activado');
      fetchServicios();
    } catch {
      toast.error('No se pudo cambiar el estado del servicio');
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('¿Seguro que deseas eliminar este servicio?')) return;
    try {
      await api.delete(`/servicios/${id}/`);
      toast.success('Servicio eliminado');
      fetchServicios();
    } catch {
      toast.error('Error al eliminar');
    }
  };

  return (
    <div className="w-full space-y-8 pb-12">
      <div>
        <h1 className="text-3xl font-bold text-primary-main">Gestión de Servicios</h1>
        <p className="text-sm text-neutral-500 mt-1">
          Administrá tratamientos, precios, duraciones, descripciones y visibilidad en el portal de pacientes.
        </p>
      </div>

      {/* Listado */}
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-neutral-100">
        {loading ? (
          <p className="text-neutral-500">Cargando...</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead>
                <tr className="border-b border-neutral-100 text-neutral-500 text-sm">
                  <th className="pb-3 font-medium">Tratamiento</th>
                  <th className="pb-3 font-medium">Precio</th>
                  <th className="pb-3 font-medium">Duración</th>
                  <th className="pb-3 font-medium">Estado</th>
                  <th className="pb-3 font-medium text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-50">
                {servicios.map(s => (
                  <tr key={s.id} className={!s.is_active ? 'opacity-60' : ''}>
                    <td className="py-4 pr-4">
                      <p className="font-bold text-neutral-800">{s.nombre}</p>
                      {s.descripcion && (
                        <p className="text-xs text-neutral-500 line-clamp-1 mt-0.5 max-w-md">{s.descripcion}</p>
                      )}
                    </td>
                    <td className="py-4 font-semibold text-neutral-800">
                      ${Number(s.precio_base).toLocaleString('es-AR')}
                    </td>
                    <td className="py-4 text-neutral-600">{s.duracion_minutos} min</td>
                    <td className="py-4">
                      <button
                        type="button"
                        onClick={() => handleToggleActive(s)}
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border transition-colors ${
                          s.is_active
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                            : 'bg-neutral-100 text-neutral-500 border-neutral-200 hover:bg-neutral-200'
                        }`}
                        title={s.is_active ? 'Click para pausar' : 'Click para activar'}
                      >
                        {s.is_active ? <CheckCircle2 size={13} /> : <PauseCircle size={13} />}
                        {s.is_active ? 'Activo' : 'Pausado'}
                      </button>
                    </td>
                    <td className="py-4">
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => handleEdit(s)}
                          className="p-2 bg-neutral-800 text-white rounded-lg hover:bg-neutral-900"
                          title="Editar"
                        >
                          <Edit2 size={16} />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(s.id)}
                          className="p-2 bg-rose-500 text-white rounded-lg hover:bg-rose-600"
                          title="Eliminar"
                        >
                          <Trash2 size={16} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {servicios.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-6 text-center text-neutral-500">
                      No hay servicios configurados.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Formulario */}
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-neutral-100">
        <h2 className="text-xl font-bold text-neutral-800 mb-4">
          {editing ? `Editar Servicio: ${editing.nombre}` : 'Crear Nuevo Servicio'}
        </h2>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-sm font-medium text-neutral-600 mb-1">Nombre *</label>
              <input
                required
                type="text"
                value={nombre}
                onChange={e => setNombre(e.target.value)}
                placeholder="Ej: Limpieza Facial Profunda"
                className="w-full p-3 rounded-xl border border-neutral-200 outline-none focus:border-primary-main"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-neutral-600 mb-1">Precio Base ($) *</label>
              <input
                required
                type="number"
                step="0.01"
                min="0"
                value={precio}
                onChange={e => setPrecio(e.target.value)}
                className="w-full p-3 rounded-xl border border-neutral-200 outline-none focus:border-primary-main"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-neutral-600 mb-1">Duración (min) *</label>
              <input
                required
                type="number"
                min="15"
                step="5"
                value={duracion}
                onChange={e => setDuracion(e.target.value)}
                className="w-full p-3 rounded-xl border border-neutral-200 outline-none focus:border-primary-main"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-neutral-600 mb-1">Descripción (visible para pacientes)</label>
            <textarea
              rows={3}
              value={descripcion}
              onChange={e => setDescripcion(e.target.value)}
              placeholder="Describí brevemente qué incluye el tratamiento..."
              className="w-full p-3 rounded-xl border border-neutral-200 outline-none focus:border-primary-main"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
            <div>
              <label className="block text-sm font-medium text-neutral-600 mb-1">Imagen (opcional)</label>
              <input
                type="file"
                accept="image/*"
                onChange={e => setImagen(e.target.files?.[0] || null)}
                className="w-full text-xs text-neutral-600 file:mr-3 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-primary-light file:text-primary-main hover:file:opacity-90"
              />
            </div>
            <label className="flex items-center gap-2.5 p-3 rounded-xl bg-neutral-50 border border-neutral-200 cursor-pointer text-sm font-medium text-neutral-700">
              <input
                type="checkbox"
                checked={isActive}
                onChange={e => setIsActive(e.target.checked)}
                className="w-4 h-4 rounded accent-primary-main"
              />
              Visible y disponible para reservar en el portal
            </label>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            {editing && (
              <button
                type="button"
                onClick={resetForm}
                className="px-6 py-3 bg-neutral-100 text-neutral-600 font-bold rounded-xl hover:bg-neutral-200"
              >
                Cancelar
              </button>
            )}
            <button
              type="submit"
              disabled={saving}
              className="px-6 py-3 bg-primary-main text-white font-bold rounded-xl hover:bg-primary-hover transition-colors disabled:opacity-50"
            >
              {saving ? 'Guardando...' : editing ? 'Guardar Cambios' : 'Crear Servicio'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
