import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { Plus, Save } from "lucide-react";
import { api, errMsg, fdate, todayISO, CAT_LABEL } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { PageHeader, Card, Field, NativeSelect, TextInput, StatusBadge, Money, Empty, Table, Th, Td, KV, useList } from "@/components/common";

const EST = [{ v: "planificado", l: "Planificado" }, { v: "en_curso", l: "En curso" }, { v: "finalizado", l: "Finalizado" }, { v: "facturado", l: "Facturado" }, { v: "cerrado", l: "Cerrado" }, { v: "anulado", l: "Anulado" }];
const TIPOS = [{ v: "puntual", l: "Trabajo puntual" }, { v: "obra", l: "Obra / reforma" }, { v: "instalacion", l: "Instalación" }, { v: "reparacion", l: "Reparación" }];

function TrabajoForm({ form, setForm, clientes }) {
  const [lugares, setLugares] = useState([]);
  useEffect(() => {
    if (form.cliente_id) api.get(`/m/lugares?cliente_id=${form.cliente_id}`).then((r) => setLugares(r.data));
  }, [form.cliente_id]);
  const set = (k) => (v) => setForm({ ...form, [k]: v?.target ? v.target.value : v });
  return (
    <div className="grid grid-cols-2 gap-3">
      <Field label="Cliente *" className="col-span-2"><NativeSelect testid="trabajo-cliente" value={form.cliente_id} onChange={(v) => setForm({ ...form, cliente_id: v, lugar_id: "" })} options={(clientes || []).map((c) => ({ v: c.id, l: c.nombre }))} placeholder="Seleccione…" /></Field>
      <Field label="Lugar de trabajo" className="col-span-2"><NativeSelect testid="trabajo-lugar" value={form.lugar_id} onChange={set("lugar_id")} options={lugares.map((l) => ({ v: l.id, l: l.nombre }))} placeholder="Sin lugar" /></Field>
      <Field label="Título *" className="col-span-2"><TextInput data-testid="trabajo-titulo" value={form.titulo || ""} onChange={set("titulo")} /></Field>
      <Field label="Tipo"><NativeSelect value={form.tipo} onChange={set("tipo")} options={TIPOS} /></Field>
      <Field label="Estado"><NativeSelect testid="trabajo-estado" value={form.estado} onChange={set("estado")} options={EST} /></Field>
      <Field label="Fecha inicio"><TextInput type="date" value={form.fecha_inicio || ""} onChange={set("fecha_inicio")} /></Field>
      <Field label="Fecha finalización"><TextInput type="date" value={form.fecha_fin || ""} onChange={set("fecha_fin")} /></Field>
      <Field label="Importe presupuestado (base)"><TextInput data-testid="trabajo-importe" type="number" step="0.01" value={form.importe_presupuestado ?? ""} onChange={set("importe_presupuestado")} /></Field>
      <Field label="Responsable"><TextInput value={form.responsable || ""} onChange={set("responsable")} /></Field>
      <Field label="Descripción" className="col-span-2"><Textarea rows={3} className="text-[13px]" value={form.descripcion || ""} onChange={set("descripcion")} /></Field>
    </div>
  );
}

const FILTROS = [{ v: "activos", l: "Activos (en marcha)" }, ...EST, { v: "todos", l: "Todos" }];

export function TrabajosList() {
  const [estado, setEstado] = useState("activos");
  const [items, reload] = useList(`/trabajos?estado=${estado}`);
  const [clientes] = useList("/m/clientes");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({});
  const { canWrite } = useAuth();
  const nav = useNavigate();
  const save = async () => {
    if (!form.cliente_id || !form.titulo) return toast.error("Cliente y título son obligatorios");
    try { const r = await api.post("/trabajos", form); toast.success(`Trabajo ${r.data.referencia} creado`); setOpen(false); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="fade-in">
      <PageHeader title="Trabajos y obras" subtitle="Seguimiento económico de cada actividad">
        <NativeSelect testid="trabajos-filter-estado" value={estado} onChange={setEstado} options={FILTROS} className="w-56" />
        {canWrite && <Button data-testid="trabajo-new-button" onClick={() => { setForm({ estado: "en_curso", tipo: "puntual", fecha_inicio: todayISO() }); setOpen(true); }} className="bg-[#1e3a5f] hover:bg-[#162c49] h-[34px]"><Plus /> Nuevo trabajo</Button>}
      </PageHeader>
      <Card>
        {items && items.length === 0 ? <Empty text={estado === "activos" ? "No hay trabajos en marcha. Los trabajos totalmente facturados se consultan en el filtro «Facturado» o «Todos»." : undefined} /> : (
          <Table testid="trabajos-table">
            <thead><tr><Th>Referencia</Th><Th>Cliente</Th><Th>Título</Th><Th>Estado</Th><Th right>Presupuestado</Th><Th right>Facturado</Th><Th right>Cobrado</Th><Th right>Gastos</Th><Th right>Resultado</Th></tr></thead>
            <tbody>
              {(items || []).map((t) => (
                <tr key={t.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/trabajos/${t.id}`)} data-testid={`trabajo-row-${t.id}`}>
                  <Td className="font-medium text-[#1e3a5f]">{t.referencia}</Td><Td>{t.cliente_nombre}</Td><Td>{t.titulo}</Td><Td><StatusBadge s={t.estado} /></Td>
                  <Td right><Money v={t.economia.presupuestado} /></Td><Td right><Money v={t.economia.facturado} /></Td><Td right><Money v={t.economia.cobrado} /></Td>
                  <Td right><Money v={t.economia.gastos_directos} /></Td><Td right className="font-semibold"><Money v={t.economia.resultado} /></Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl" data-testid="trabajo-dialog">
          <DialogHeader><DialogTitle>Nuevo trabajo</DialogTitle></DialogHeader>
          <TrabajoForm form={form} setForm={setForm} clientes={clientes} />
          <DialogFooter><Button variant="outline" onClick={() => setOpen(false)}>Cancelar</Button><Button data-testid="trabajo-save-button" onClick={save} className="bg-[#1e3a5f] hover:bg-[#162c49]">Crear</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export function TrabajoDetalle() {
  const { id } = useParams();
  const [t, setT] = useState(null);
  const [form, setForm] = useState(null);
  const [clientes] = useList("/m/clientes");
  const { canWrite } = useAuth();
  const nav = useNavigate();
  const load = () => api.get(`/trabajos/${id}`).then((r) => { setT(r.data); setForm(r.data); });
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [id]);
  if (!t) return null;
  const e = t.economia;
  const save = async () => { try { await api.put(`/trabajos/${id}`, form); toast.success("Guardado"); load(); } catch (err) { toast.error(errMsg(err)); } };
  const newFactura = async (clase) => {
    try {
      const r = await api.post("/facturas", { clase, cliente_id: t.cliente_id, lugar_id: t.lugar_id, trabajo_id: t.id, presupuesto_id: t.presupuesto_id, lineas: [], observaciones: `Trabajo ${t.referencia}` });
      nav(`/facturas/${r.data.id}`);
    } catch (err) { toast.error(errMsg(err)); }
  };
  return (
    <div className="fade-in space-y-4">
      <PageHeader title={`${t.referencia} · ${t.titulo}`} subtitle={<span className="inline-flex items-center gap-2"><StatusBadge s={t.estado} testid="trabajo-estado-badge" /> {t.cliente_nombre}{t.presupuesto_numero && <> · Presupuesto <Link className="underline" to={`/presupuestos/${t.presupuesto_id}`}>{t.presupuesto_numero}</Link></>}</span>}>
        {canWrite && <Button variant="outline" className="h-[34px]" data-testid="trabajo-factura-parcial-button" onClick={() => newFactura("parcial")}><Plus /> Factura parcial</Button>}
        {canWrite && <Button variant="outline" className="h-[34px]" data-testid="trabajo-factura-button" onClick={() => newFactura("trabajo")}><Plus /> Factura</Button>}
        {canWrite && <Button variant="outline" className="h-[34px]" data-testid="trabajo-gasto-button" onClick={() => nav(`/gastos?trabajo=${t.id}`)}><Plus /> Gasto</Button>}
      </PageHeader>
      <div className="grid gap-3 grid-cols-2 md:grid-cols-4 xl:grid-cols-7" data-testid="trabajo-economia">
        {[["Presupuestado", e.presupuestado], ["Facturado (base)", e.facturado], ["Cobrado", e.cobrado], ["Pendiente de cobro", e.pendiente_cobro], ["Gastos directos", e.gastos_directos], ["Personal imputado", e.personal], ["Resultado", e.resultado]].map(([k, v]) => (
          <div key={k} className="rounded-md border border-slate-300/80 bg-white p-3">
            <div className="text-[11px] text-slate-500">{k}</div>
            <div className={`mt-1 text-[18px] font-semibold tabular-nums ${k === "Resultado" ? (v >= 0 ? "text-emerald-700" : "text-red-700") : "text-slate-900"}`} data-testid={`trabajo-kpi-${k.split(" ")[0].toLowerCase()}`}><Money v={v} /></div>
          </div>
        ))}
      </div>
      <div className="text-[12px] text-slate-500">Margen: {e.margen === null ? "—" : `${e.margen.toLocaleString("es-ES")} %`} · Pendiente de facturar: <Money v={e.pendiente_facturar} /> · Gastos pendientes de pago: <Money v={e.gastos_pendientes_pago} /> · Personal: coste de los meses imputado a este trabajo (exclusivo o compartido).</div>
      <div className="grid lg:grid-cols-[1fr_420px] gap-4">
        <div className="space-y-4">
          <Card title="Facturas del trabajo">
            {t.facturas.length === 0 ? <Empty text="Sin facturas" /> : (
              <Table testid="trabajo-facturas-table">
                <thead><tr><Th>Número</Th><Th>Fecha</Th><Th>Tipo</Th><Th>Estado</Th><Th right>Base</Th><Th right>Total</Th></tr></thead>
                <tbody>{t.facturas.map((f) => (
                  <tr key={f.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/facturas/${f.id}`)}>
                    <Td className="font-medium">{f.numero || "Borrador"}</Td><Td>{fdate(f.fecha)}</Td><Td>{f.clase}</Td><Td><StatusBadge s={f.estado} /></Td><Td right><Money v={f.base_imponible} /></Td><Td right><Money v={f.total} /></Td>
                  </tr>))}</tbody>
              </Table>
            )}
          </Card>
          <Card title="Gastos imputados">
            {t.gastos.length === 0 ? <Empty text="Sin gastos" /> : (
              <Table testid="trabajo-gastos-table">
                <thead><tr><Th>Fecha</Th><Th>Proveedor</Th><Th>Concepto</Th><Th>Categoría</Th><Th>Pago</Th><Th right>Total</Th><Th right>Coste</Th></tr></thead>
                <tbody>{t.gastos.map((g) => (
                  <tr key={g.id}><Td>{fdate(g.fecha)}</Td><Td>{g.proveedor_nombre}</Td><Td>{g.concepto}</Td><Td>{CAT_LABEL[g.categoria]}</Td><Td><StatusBadge s={g.estado_pago} /></Td><Td right><Money v={g.total} /></Td><Td right><Money v={g.coste} /></Td></tr>
                ))}</tbody>
              </Table>
            )}
          </Card>
        </div>
        <Card title="Ficha del trabajo" action={canWrite && <Button size="sm" data-testid="trabajo-update-button" onClick={save} className="bg-[#1e3a5f] hover:bg-[#162c49]"><Save /> Guardar</Button>}>
          <fieldset disabled={!canWrite}><TrabajoForm form={form} setForm={setForm} clientes={clientes} /></fieldset>
          <div className="mt-3"><KV k="Creado" v={fdate(t.creado)} /></div>
        </Card>
      </div>
    </div>
  );
}
