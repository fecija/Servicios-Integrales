import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { Plus, FileDown, Send, Check, X, Ban, HardHat, Receipt, Save } from "lucide-react";
import { api, errMsg, fdate, todayISO, openPdf, eur } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import LineEditor from "@/components/LineEditor";
import { PageHeader, Card, Field, NativeSelect, TextInput, StatusBadge, Money, Empty, Table, Th, Td, useList } from "@/components/common";

const ESTADOS = [["", "Todos"], ["en_preparacion", "En preparación"], ["presentado", "Presentado"], ["aprobado", "Aprobado (pendiente de facturar)"], ["facturado", "Facturado"], ["rechazado", "Rechazado"], ["anulado", "Anulado"]];

export function PresupuestosList() {
  const [estado, setEstado] = useState("");
  const [items] = useList(`/presupuestos${estado ? `?estado=${estado}` : ""}`);
  const { canWrite } = useAuth();
  const nav = useNavigate();
  return (
    <div className="fade-in">
      <PageHeader title="Presupuestos" subtitle="Propuestas económicas a clientes">
        {canWrite && <Button data-testid="presupuesto-new-button" onClick={() => nav("/presupuestos/nuevo")} className="bg-[#1e3a5f] hover:bg-[#162c49] h-[34px]"><Plus /> Nuevo presupuesto</Button>}
      </PageHeader>
      <div className="flex gap-1 mb-3 flex-wrap">
        {ESTADOS.map(([v, l]) => (
          <button key={v} data-testid={`presupuesto-filter-${v || "todos"}`} onClick={() => setEstado(v)}
            className={`px-3 py-1.5 rounded-md text-[12px] border ${estado === v ? "bg-[#1e3a5f] text-white border-[#1e3a5f]" : "bg-white border-slate-300 text-slate-600 hover:bg-slate-50"}`}>{l}</button>
        ))}
      </div>
      <Card>
        {items && items.length === 0 ? <Empty /> : (
          <Table testid="presupuestos-table">
            <thead><tr><Th>Número</Th><Th>Fecha</Th><Th>Cliente</Th><Th>Título</Th><Th>Estado</Th><Th right>Base</Th><Th right>Total</Th></tr></thead>
            <tbody>
              {(items || []).map((p) => (
                <tr key={p.id} onClick={() => nav(`/presupuestos/${p.id}`)} className="cursor-pointer hover:bg-slate-50" data-testid={`presupuesto-row-${p.id}`}>
                  <Td className="font-medium text-[#1e3a5f]">{p.numero}</Td><Td>{fdate(p.fecha)}</Td><Td>{p.cliente_nombre}</Td><Td>{p.titulo}</Td>
                  <Td><StatusBadge s={p.estado} /></Td><Td right><Money v={p.base_imponible} /></Td><Td right className="font-medium"><Money v={p.total} /></Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </div>
  );
}

const EMPTY = { fecha: todayISO(), validez_dias: 30, cliente_id: "", lugar_id: "", titulo: "", descripcion: "", condiciones: "", observaciones: "", lineas: [] };

export function PresupuestoEditor() {
  const { id } = useParams();
  const isNew = id === "nuevo";
  const nav = useNavigate();
  const { canWrite } = useAuth();
  const [p, setP] = useState(isNew ? EMPTY : null);
  const [clientes] = useList("/m/clientes");
  const [catalogo] = useList("/m/catalogo");
  const [empresa] = useList("/empresa");
  const [lugares, setLugares] = useState([]);
  const load = () => api.get(`/presupuestos/${id}`).then((r) => setP(r.data));
  useEffect(() => { if (!isNew) load(); /* eslint-disable-next-line */ }, [id]);
  useEffect(() => {
    if (p?.cliente_id) api.get(`/m/lugares?cliente_id=${p.cliente_id}`).then((r) => setLugares(r.data));
    else setLugares([]);
  }, [p?.cliente_id]);
  if (!p) return null;
  const editable = canWrite && (isNew || ["en_preparacion", "presentado"].includes(p.estado));
  const set = (k) => (v) => setP({ ...p, [k]: v?.target ? v.target.value : v });

  const save = async () => {
    if (!p.cliente_id) return toast.error("Seleccione un cliente");
    try {
      const r = isNew ? await api.post("/presupuestos", p) : await api.put(`/presupuestos/${id}`, p);
      toast.success("Presupuesto guardado");
      if (isNew) nav(`/presupuestos/${r.data.id}`, { replace: true });
      else setP({ ...p, ...r.data });
    } catch (e) { toast.error(errMsg(e)); }
  };
  const act = async (fn, msg) => { try { await fn(); toast.success(msg); load(); } catch (e) { toast.error(errMsg(e)); } };
  const estado = (s) => act(() => api.post(`/presupuestos/${id}/estado`, { estado: s }), "Estado actualizado");
  const toTrabajo = async () => { try { const r = await api.post(`/presupuestos/${id}/convertir-trabajo`); toast.success(`Trabajo ${r.data.referencia} creado`); nav(`/trabajos/${r.data.id}`); } catch (e) { toast.error(errMsg(e)); } };
  const toFactura = async (confirmar = false) => {
    try { const r = await api.post(`/presupuestos/${id}/convertir-factura`, { confirmar }); toast.success("Borrador de factura creado"); nav(`/facturas/${r.data.id}`); }
    catch (e) { if (e.response?.status === 409 && window.confirm(errMsg(e))) return toFactura(true); if (e.response?.status !== 409) toast.error(errMsg(e)); }
  };

  return (
    <div className="fade-in space-y-4">
      <PageHeader title={isNew ? "Nuevo presupuesto" : `Presupuesto ${p.numero}`} subtitle={!isNew && <span className="inline-flex gap-2 items-center"><StatusBadge s={p.estado} testid="presupuesto-estado" /> {p.cliente_nombre}</span>}>
        {!isNew && <Button variant="outline" className="h-[34px]" data-testid="presupuesto-pdf-button" onClick={() => openPdf(`/presupuestos/${id}/pdf`)}><FileDown /> PDF</Button>}
        {!isNew && canWrite && p.estado === "en_preparacion" && <Button variant="outline" className="h-[34px]" data-testid="presupuesto-presentar-button" onClick={() => estado("presentado")}><Send /> Presentar</Button>}
        {!isNew && canWrite && ["en_preparacion", "presentado"].includes(p.estado) && (
          <>
            <Button variant="outline" className="h-[34px] text-emerald-800" data-testid="presupuesto-aprobar-button" onClick={() => estado("aprobado")}><Check /> Aprobar</Button>
            <Button variant="outline" className="h-[34px] text-red-700" data-testid="presupuesto-rechazar-button" onClick={() => estado("rechazado")}><X /> Rechazar</Button>
          </>
        )}
        {!isNew && canWrite && !p.trabajo_id && !["anulado"].includes(p.estado) && !(p.facturas || []).length && <Button variant="ghost" className="h-[34px]" data-testid="presupuesto-anular-button" onClick={() => estado("anulado")}><Ban /> Anular</Button>}
        {!isNew && canWrite && ["aprobado", "facturado"].includes(p.estado) && !p.trabajo_id && <Button variant="outline" className="h-[34px]" data-testid="presupuesto-to-trabajo-button" onClick={toTrabajo}><HardHat /> Convertir en trabajo</Button>}
        {!isNew && canWrite && p.estado === "aprobado" && <Button variant="outline" className="h-[34px]" data-testid="presupuesto-to-factura-button" onClick={() => toFactura()}><Receipt /> Facturar</Button>}
        {editable && <Button data-testid="presupuesto-save-button" onClick={save} className="bg-[#1e3a5f] hover:bg-[#162c49] h-[34px]"><Save /> Guardar</Button>}
      </PageHeader>

      {!isNew && (p.trabajo_id || (p.facturas || []).length > 0) && (
        <div className="rounded-md border border-blue-200 bg-blue-50 px-4 py-2 text-[13px] text-blue-900 flex flex-wrap gap-4" data-testid="presupuesto-trazabilidad">
          {p.trabajo_id && <Link className="underline" to={`/trabajos/${p.trabajo_id}`}>Ver trabajo asociado</Link>}
          {(p.facturas || []).map((f) => <Link key={f.id} className="underline" to={`/facturas/${f.id}`}>Factura {f.numero || "(borrador)"}{f.estado === "anulada" ? " (anulada)" : ""}</Link>)}
          <span className="ml-auto" data-testid="presupuesto-facturado">Facturado (base): <b>{eur(p.importe_facturado || 0)}</b> de {eur(p.base_imponible)}</span>
        </div>
      )}

      <Card title="Datos generales">
        <fieldset disabled={!editable} className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <Field label="Cliente *" className="md:col-span-2">
            <NativeSelect testid="presupuesto-cliente" value={p.cliente_id} onChange={(v) => setP({ ...p, cliente_id: v, lugar_id: "" })} options={(clientes || []).map((c) => ({ v: c.id, l: c.nombre }))} placeholder="Seleccione…" />
          </Field>
          <Field label="Lugar de trabajo" className="md:col-span-2">
            <NativeSelect testid="presupuesto-lugar" value={p.lugar_id} onChange={set("lugar_id")} options={lugares.map((l) => ({ v: l.id, l: l.nombre }))} placeholder="Sin lugar específico" />
          </Field>
          <Field label="Fecha"><TextInput type="date" data-testid="presupuesto-fecha" value={p.fecha} onChange={set("fecha")} /></Field>
          <Field label="Validez (días)"><TextInput type="number" value={p.validez_dias} onChange={set("validez_dias")} /></Field>
          <Field label="Título" className="md:col-span-2"><TextInput data-testid="presupuesto-titulo" value={p.titulo} onChange={set("titulo")} /></Field>
          <Field label="Descripción del trabajo" className="md:col-span-4"><Textarea data-testid="presupuesto-descripcion" rows={2} className="text-[13px]" value={p.descripcion} onChange={set("descripcion")} /></Field>
        </fieldset>
      </Card>
      <Card title="Líneas">
        <LineEditor lineas={p.lineas} onChange={set("lineas")} catalogo={catalogo || []} tiposIva={empresa?.tipos_iva} readOnly={!editable} />
      </Card>
      <Card title="Condiciones y observaciones">
        <fieldset disabled={!editable} className="grid md:grid-cols-2 gap-3">
          <Field label="Condiciones particulares"><Textarea rows={3} className="text-[13px]" value={p.condiciones} onChange={set("condiciones")} /></Field>
          <Field label="Observaciones"><Textarea rows={3} className="text-[13px]" value={p.observaciones} onChange={set("observaciones")} /></Field>
        </fieldset>
      </Card>
      {!isNew && (p.historial || []).length > 0 && (
        <Card title="Historial de estados">
          {p.historial.map((h, i) => <div key={i} className="text-[12px] text-slate-600 py-0.5"><StatusBadge s={h.estado} /> {new Date(h.fecha).toLocaleString("es-ES")} · {h.usuario}</div>)}
        </Card>
      )}
    </div>
  );
}
