import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { Plus, FileDown, Save, Trash2, Stamp, Undo2, Ban, ShieldCheck } from "lucide-react";
import { api, errMsg, fdate, fdatetime, todayISO, openPdf, FORMAS_COBRO } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import LineEditor, { Totals } from "@/components/LineEditor";
import { PageHeader, Card, Field, NativeSelect, TextInput, StatusBadge, Money, Empty, Table, Th, Td, KV, ReasonDialog, useList } from "@/components/common";

const CLASES = [{ v: "ordinaria", l: "Ordinaria" }, { v: "trabajo", l: "De trabajo concreto" }, { v: "periodica", l: "Servicio periódico" }, { v: "parcial", l: "Parcial / por fases" }];
const CLASE_LBL = { ...Object.fromEntries(CLASES.map((c) => [c.v, c.l])), rectificativa: "Rectificativa" };

export function FacturasList() {
  const [estado, setEstado] = useState("");
  const [items] = useList(`/facturas${estado ? `?estado=${estado}` : ""}`);
  const [clientes] = useList("/m/clientes");
  const [open, setOpen] = useState(false);
  const [nf, setNf] = useState({ clase: "ordinaria", cliente_id: "" });
  const { canWrite } = useAuth();
  const nav = useNavigate();
  const create = async () => {
    if (!nf.cliente_id) return toast.error("Seleccione cliente");
    try { const r = await api.post("/facturas", { ...nf, lineas: [] }); nav(`/facturas/${r.data.id}`); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="fade-in">
      <PageHeader title="Facturación" subtitle="Los borradores no consumen numeración. Las facturas emitidas son inalterables.">
        <NativeSelect testid="facturas-filter-estado" value={estado} onChange={setEstado} options={[{ v: "borrador", l: "Borradores" }, { v: "emitida", l: "Emitidas" }, { v: "anulada", l: "Anuladas" }]} placeholder="Todas" className="w-40" />
        {canWrite && <Button data-testid="factura-new-button" onClick={() => setOpen(true)} className="bg-[#1e3a5f] hover:bg-[#162c49] h-[34px]"><Plus /> Nueva factura</Button>}
      </PageHeader>
      <Card>
        {items && items.length === 0 ? <Empty /> : (
          <Table testid="facturas-table">
            <thead><tr><Th>Número</Th><Th>Fecha</Th><Th>Cliente</Th><Th>Tipo</Th><Th>Estado</Th><Th>Cobro</Th><Th right>Base</Th><Th right>Total</Th><Th right>Pendiente</Th></tr></thead>
            <tbody>
              {(items || []).map((f) => (
                <tr key={f.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/facturas/${f.id}`)} data-testid={`factura-row-${f.id}`}>
                  <Td className="font-medium text-[#1e3a5f]">{f.numero || <span className="text-slate-400 italic">sin número</span>}</Td><Td>{fdate(f.fecha)}</Td>
                  <Td>{f.cliente_snapshot?.nombre}</Td><Td>{f.tipo_factura !== "F1" ? `${f.tipo_factura} · ` : ""}{CLASE_LBL[f.clase]}</Td>
                  <Td><StatusBadge s={f.estado} /></Td><Td><StatusBadge s={f.estado_cobro} /></Td>
                  <Td right><Money v={f.base_imponible} /></Td><Td right className="font-medium"><Money v={f.total} /></Td><Td right><Money v={f.pendiente} /></Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent data-testid="factura-new-dialog">
          <DialogHeader><DialogTitle>Nuevo borrador de factura</DialogTitle><DialogDescription>Podrá completar las líneas antes de emitirla.</DialogDescription></DialogHeader>
          <Field label="Cliente *"><NativeSelect testid="factura-new-cliente" value={nf.cliente_id} onChange={(v) => setNf({ ...nf, cliente_id: v })} options={(clientes || []).map((c) => ({ v: c.id, l: c.nombre }))} placeholder="Seleccione…" /></Field>
          <Field label="Tipo"><NativeSelect testid="factura-new-clase" value={nf.clase} onChange={(v) => setNf({ ...nf, clase: v })} options={CLASES} /></Field>
          <DialogFooter><Button data-testid="factura-new-create" onClick={create} className="bg-[#1e3a5f] hover:bg-[#162c49]">Crear borrador</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function BorradorEditor({ f, reload }) {
  const [d, setD] = useState(f);
  const [lugares, setLugares] = useState([]);
  const [confirm, setConfirm] = useState(false);
  const [clientes] = useList("/m/clientes");
  const [catalogo] = useList("/m/catalogo");
  const [trabajos] = useList("/trabajos");
  const [empresa] = useList("/empresa");
  const nav = useNavigate();
  useEffect(() => { if (d.cliente_id) api.get(`/m/lugares?cliente_id=${d.cliente_id}`).then((r) => setLugares(r.data)); }, [d.cliente_id]);
  const set = (k) => (v) => setD({ ...d, [k]: v?.target ? v.target.value : v });
  const save = async (silent) => {
    try { await api.put(`/facturas/${f.id}`, d); if (!silent) toast.success("Borrador guardado"); return true; } catch (e) { toast.error(errMsg(e)); return false; }
  };
  const emitir = async () => {
    if (!(await save(true))) return;
    try { const r = await api.post(`/facturas/${f.id}/emitir`, {}); toast.success(`Factura ${r.data.numero} emitida`); setConfirm(false); reload(); } catch (e) { toast.error(errMsg(e)); setConfirm(false); }
  };
  const del = async () => { if (!window.confirm("¿Eliminar este borrador?")) return; try { await api.delete(`/facturas/${f.id}`); nav("/facturas"); } catch (e) { toast.error(errMsg(e)); } };
  const rect = f.clase === "rectificativa";
  return (
    <div className="fade-in space-y-4">
      <PageHeader title={rect ? `Borrador de rectificativa (${f.tipo_factura})` : "Borrador de factura"} subtitle={<span className="inline-flex items-center gap-2"><StatusBadge s="borrador" testid="factura-estado" /> Sin número hasta su emisión</span>}>
        <Button variant="ghost" className="h-[34px] text-red-700" data-testid="factura-delete-button" onClick={del}><Trash2 /> Eliminar</Button>
        <Button variant="outline" className="h-[34px]" data-testid="factura-preview-button" onClick={async () => { await save(true); openPdf(`/facturas/${f.id}/pdf`); }}><FileDown /> Vista previa</Button>
        <Button variant="outline" className="h-[34px]" data-testid="factura-save-button" onClick={() => save()}><Save /> Guardar</Button>
        <Button data-testid="factura-emitir-button" onClick={() => setConfirm(true)} className="bg-[#1e3a5f] hover:bg-[#162c49] h-[34px]"><Stamp /> Emitir factura</Button>
      </PageHeader>
      {rect && <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-2 text-[13px] text-amber-900">Rectifica a <b>{f.factura_rectificada_numero}</b> · {f.tipo_rectificativa === "S" ? "por sustitución (importes completos que sustituyen a la original)" : "por diferencias (introduzca solo la diferencia; cantidades negativas para abonos)"} · Motivo: {f.motivo_rectificacion}</div>}
      <Card title="Datos de la factura">
        <div className="grid md:grid-cols-4 gap-3">
          <Field label="Cliente *" className="md:col-span-2"><NativeSelect testid="factura-cliente" disabled={rect} value={d.cliente_id} onChange={(v) => setD({ ...d, cliente_id: v, lugar_id: "" })} options={(clientes || []).map((c) => ({ v: c.id, l: `${c.nombre}${c.nif ? "" : " (sin NIF)"}` }))} /></Field>
          <Field label="Lugar de trabajo" className="md:col-span-2"><NativeSelect testid="factura-lugar" value={d.lugar_id} onChange={set("lugar_id")} options={lugares.map((l) => ({ v: l.id, l: l.nombre }))} placeholder="—" /></Field>
          {!rect && <Field label="Tipo"><NativeSelect testid="factura-clase" value={d.clase} onChange={set("clase")} options={CLASES} /></Field>}
          <Field label="Trabajo relacionado"><NativeSelect testid="factura-trabajo" value={d.trabajo_id} onChange={set("trabajo_id")} options={(trabajos || []).filter((t) => t.cliente_id === d.cliente_id).map((t) => ({ v: t.id, l: `${t.referencia} · ${t.titulo}` }))} placeholder="Ninguno" /></Field>
          <Field label="Fecha de operación (si distinta)"><TextInput type="date" value={d.fecha_operacion || ""} onChange={set("fecha_operacion")} /></Field>
          <Field label="Días hasta vencimiento"><TextInput data-testid="factura-dias-vencimiento" type="number" placeholder={`${empresa?.dias_vencimiento ?? 30}`} value={d.dias_vencimiento ?? ""} onChange={set("dias_vencimiento")} /></Field>
          <Field label="Forma de pago" className="md:col-span-2"><TextInput value={d.forma_pago || ""} onChange={set("forma_pago")} /></Field>
          <Field label="Observaciones" className="md:col-span-2"><Textarea rows={2} className="text-[13px]" value={d.observaciones || ""} onChange={set("observaciones")} /></Field>
        </div>
        <p className="text-[11px] text-slate-500 mt-3">La fecha de expedición será la del día de emisión. El número se asignará de forma correlativa al emitir.</p>
      </Card>
      <Card title="Líneas"><LineEditor lineas={d.lineas} onChange={set("lineas")} catalogo={catalogo || []} tiposIva={empresa?.tipos_iva} /></Card>
      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent data-testid="emitir-dialog">
          <DialogHeader>
            <DialogTitle>¿Emitir la factura?</DialogTitle>
            <DialogDescription>Se asignará el número definitivo, se generará el registro de facturación con huella encadenada y el código QR. Una vez emitida no podrá modificarse ni eliminarse: solo rectificarse o anularse.</DialogDescription>
          </DialogHeader>
          <DialogFooter><Button variant="outline" onClick={() => setConfirm(false)}>Cancelar</Button><Button data-testid="emitir-confirm-button" onClick={emitir} className="bg-[#1e3a5f] hover:bg-[#162c49]">Emitir definitivamente</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function CobroDialog({ f, open, onOpenChange, onDone }) {
  const [c, setC] = useState({});
  const [exceso, setExceso] = useState(null);
  useEffect(() => { if (open) { setC({ fecha: todayISO(), importe: f.pendiente, forma: "transferencia" }); setExceso(null); } }, [open, f.pendiente]);
  const save = async (confirmar) => {
    try { await api.post(`/facturas/${f.id}/cobros`, { ...c, confirmar_exceso: !!confirmar }); toast.success("Cobro registrado"); onOpenChange(false); onDone(); }
    catch (e) { if (e.response?.status === 409) setExceso(errMsg(e)); else toast.error(errMsg(e)); }
  };
  const set = (k) => (v) => { setExceso(null); setC({ ...c, [k]: v?.target ? v.target.value : v }); };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent data-testid="cobro-dialog">
        <DialogHeader><DialogTitle>Registrar cobro · {f.numero}</DialogTitle><DialogDescription>Pendiente: <Money v={f.pendiente} /></DialogDescription></DialogHeader>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Fecha"><TextInput type="date" data-testid="cobro-fecha" value={c.fecha || ""} onChange={set("fecha")} /></Field>
          <Field label="Importe"><TextInput type="number" step="0.01" data-testid="cobro-importe" value={c.importe ?? ""} onChange={set("importe")} /></Field>
          <Field label="Forma de cobro"><NativeSelect testid="cobro-forma" value={c.forma} onChange={set("forma")} options={FORMAS_COBRO} /></Field>
          <Field label="Referencia / cuenta"><TextInput data-testid="cobro-referencia" value={c.referencia || ""} onChange={set("referencia")} /></Field>
          <Field label="Observaciones" className="col-span-2"><TextInput value={c.observaciones || ""} onChange={set("observaciones")} /></Field>
        </div>
        {exceso && <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-[13px] text-amber-900" data-testid="cobro-exceso-warning">{exceso}</div>}
        <DialogFooter>
          {exceso ? <Button data-testid="cobro-confirm-exceso" onClick={() => save(true)} className="bg-amber-700 hover:bg-amber-800">Confirmar exceso</Button>
            : <Button data-testid="cobro-save-button" onClick={() => save(false)} className="bg-[#1e3a5f] hover:bg-[#162c49]">Registrar</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function RectDialog({ f, open, onOpenChange }) {
  const [r, setR] = useState({ tipo_rectificativa: "R1", modo: "I", motivo: "" });
  const nav = useNavigate();
  const go = async () => { try { const res = await api.post(`/facturas/${f.id}/rectificar`, r); nav(`/facturas/${res.data.id}`); onOpenChange(false); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent data-testid="rect-dialog">
        <DialogHeader><DialogTitle>Rectificar factura {f.numero}</DialogTitle><DialogDescription>Se creará un borrador de factura rectificativa vinculado. La factura original no se modifica.</DialogDescription></DialogHeader>
        <Field label="Causa"><NativeSelect testid="rect-tipo" value={r.tipo_rectificativa} onChange={(v) => setR({ ...r, tipo_rectificativa: v })} options={[
          { v: "R1", l: "R1 · Error fundado en derecho y art. 80 Uno, Dos y Seis LIVA" }, { v: "R2", l: "R2 · Art. 80.Tres LIVA (concurso)" },
          { v: "R3", l: "R3 · Art. 80.Cuatro LIVA (créditos incobrables)" }, { v: "R4", l: "R4 · Resto de causas" }]} /></Field>
        <Field label="Modalidad"><NativeSelect testid="rect-modo" value={r.modo} onChange={(v) => setR({ ...r, modo: v })} options={[{ v: "I", l: "Por diferencias" }, { v: "S", l: "Por sustitución" }]} /></Field>
        <Field label="Motivo *"><Textarea data-testid="rect-motivo" rows={2} value={r.motivo} onChange={(e) => setR({ ...r, motivo: e.target.value })} /></Field>
        <DialogFooter><Button data-testid="rect-create-button" disabled={!r.motivo.trim()} onClick={go} className="bg-[#1e3a5f] hover:bg-[#162c49]">Crear rectificativa</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function FacturaEmitida({ f, reload }) {
  const { canWrite } = useAuth();
  const [cobro, setCobro] = useState(false);
  const [rect, setRect] = useState(false);
  const [anular, setAnular] = useState(false);
  const [anularCobro, setAnularCobro] = useState(null);
  const reg = (f.registros || [])[0];
  const doAnular = async (motivo) => { try { await api.post(`/facturas/${f.id}/anular`, { motivo }); toast.success("Factura anulada"); setAnular(false); reload(); } catch (e) { toast.error(errMsg(e)); } };
  const doAnularCobro = async (motivo) => { try { await api.post(`/cobros/${anularCobro}/anular`, { motivo }); toast.success("Cobro anulado"); setAnularCobro(null); reload(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="fade-in space-y-4">
      <PageHeader title={`Factura ${f.numero}`} subtitle={<span className="inline-flex items-center gap-2"><StatusBadge s={f.estado} testid="factura-estado" /> <StatusBadge s={f.estado_cobro} testid="factura-estado-cobro" /> {f.cliente_snapshot?.nombre}</span>}>
        <Button variant="outline" className="h-[34px]" data-testid="factura-pdf-button" onClick={() => openPdf(`/facturas/${f.id}/pdf`)}><FileDown /> PDF</Button>
        {canWrite && f.estado === "emitida" && <Button variant="outline" className="h-[34px]" data-testid="factura-rectificar-button" onClick={() => setRect(true)}><Undo2 /> Rectificar</Button>}
        {canWrite && f.estado === "emitida" && f.cobrado === 0 && <Button variant="ghost" className="h-[34px] text-red-700" data-testid="factura-anular-button" onClick={() => setAnular(true)}><Ban /> Anular</Button>}
        {canWrite && f.estado === "emitida" && f.pendiente > 0 && <Button data-testid="factura-cobro-button" onClick={() => setCobro(true)} className="bg-[#1e3a5f] hover:bg-[#162c49] h-[34px]"><Plus /> Registrar cobro</Button>}
      </PageHeader>
      {f.estado === "anulada" && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-[13px] text-red-900" data-testid="factura-anulada-banner">Anulada el {fdatetime(f.anulacion?.fecha)} por {f.anulacion?.usuario}. Motivo: {f.anulacion?.motivo}</div>}
      {(f.rectificada_por || []).length > 0 && <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-2 text-[13px] text-amber-900">Rectificada por: {f.rectificada_por.map((r) => <Link key={r.id} className="underline mr-2" to={`/facturas/${r.id}`}>{r.numero}</Link>)}</div>}
      <div className="grid lg:grid-cols-[1fr_380px] gap-4">
        <div className="space-y-4">
          <Card title="Detalle">
            <div className="grid md:grid-cols-2 gap-x-8 mb-4">
              <div><KV k="Fecha de expedición" v={fdate(f.fecha)} /><KV k="Fecha de operación" v={fdate(f.fecha_operacion)} /><KV k="Vencimiento" v={fdate(f.vencimiento)} testid="factura-vencimiento" /><KV k="Tipo" v={`${f.tipo_factura} · ${CLASE_LBL[f.clase]}`} /></div>
              <div><KV k="Cliente" v={f.cliente_snapshot?.nombre} /><KV k="NIF" v={f.cliente_snapshot?.nif} /><KV k="Domicilio" v={[f.cliente_snapshot?.direccion, f.cliente_snapshot?.poblacion].filter(Boolean).join(", ")} />
                {f.factura_rectificada_id && <KV k="Rectifica a" v={<Link className="underline" to={`/facturas/${f.factura_rectificada_id}`}>{f.factura_rectificada_numero}</Link>} />}
                {f.trabajo_id && <KV k="Trabajo" v={<Link className="underline" to={`/trabajos/${f.trabajo_id}`}>Ver trabajo</Link>} />}
                {f.presupuesto_id && <KV k="Presupuesto" v={<Link className="underline" to={`/presupuestos/${f.presupuesto_id}`}>Ver presupuesto</Link>} />}
              </div>
            </div>
            <LineEditor lineas={f.lineas} onChange={() => {}} readOnly />
          </Card>
          <Card title="Cobros" testid="factura-cobros-card">
            <div className="grid grid-cols-3 gap-3 mb-3 text-[13px]">
              <div><div className="text-[11px] text-slate-500">Total</div><Money v={f.total} className="font-semibold" /></div>
              <div><div className="text-[11px] text-slate-500">Cobrado</div><Money v={f.cobrado} className="font-semibold text-emerald-700" testid="factura-cobrado" /></div>
              <div><div className="text-[11px] text-slate-500">Pendiente</div><Money v={f.pendiente} className="font-semibold" testid="factura-pendiente" /></div>
            </div>
            {(f.cobros || []).length === 0 ? <Empty text="Sin cobros" /> : (
              <Table testid="factura-cobros-table">
                <thead><tr><Th>Fecha</Th><Th>Forma</Th><Th>Referencia</Th><Th right>Importe</Th><Th /></tr></thead>
                <tbody>{f.cobros.map((c) => (
                  <tr key={c.id} className={c.anulado ? "opacity-50 line-through" : ""}>
                    <Td>{fdate(c.fecha)}</Td><Td>{c.forma}</Td><Td>{c.referencia}{c.exceso > 0 && <span className="ml-2 text-amber-700 no-underline">(exceso {c.exceso} €)</span>}</Td><Td right><Money v={c.importe} /></Td>
                    <Td right>{canWrite && !c.anulado && <button data-testid={`cobro-anular-${c.id}`} className="text-[11px] text-red-700 hover:underline" onClick={() => setAnularCobro(c.id)}>Anular</button>}</Td>
                  </tr>))}</tbody>
              </Table>
            )}
          </Card>
        </div>
        <Card title={<span className="inline-flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-[#1e3a5f]" /> Registro VERI*FACTU</span>} testid="verifactu-block">
          {(f.registros || []).map((r) => (
            <div key={r.id} className="mb-3 last:mb-0">
              <div className="text-[11px] uppercase tracking-wide text-slate-500 mb-1">Registro de {r.tipo_registro} · nº {r.secuencia}</div>
              <KV k="Generado" v={r.FechaHoraHusoGenRegistro.replace("T", " ")} />
              <KV k="Envío AEAT" v={<StatusBadge s={r.estado_envio} />} />
              <div className="mt-2 text-[11px] text-slate-500">Huella SHA-256</div>
              <div className="font-mono text-[11px] break-all bg-slate-50 border border-slate-200 rounded p-2" data-testid={`huella-${r.tipo_registro}`}>{r.Huella}</div>
              <div className="mt-1 text-[11px] text-slate-500">Huella anterior</div>
              <div className="font-mono text-[11px] break-all text-slate-500">{r.HuellaAnterior || "(primer registro)"}</div>
            </div>
          ))}
          {reg && <div className="mt-3 text-[11px] text-slate-500 break-all">QR: {f.qr_url}</div>}
          <p className="mt-3 text-[11px] text-slate-500">El envío automático a la AEAT se activará en una fase posterior con su certificado digital. Los registros quedan pendientes de remisión.</p>
        </Card>
      </div>
      <CobroDialog f={f} open={cobro} onOpenChange={setCobro} onDone={reload} />
      <RectDialog f={f} open={rect} onOpenChange={setRect} />
      <ReasonDialog open={anular} onOpenChange={setAnular} title={`Anular factura ${f.numero}`} description="Se generará un registro de anulación encadenado. Use la anulación solo si la factura no debió expedirse; para corregir importes o datos utilice una rectificativa." onConfirm={doAnular} confirmText="Anular factura" testid="anular-factura" />
      <ReasonDialog open={!!anularCobro} onOpenChange={() => setAnularCobro(null)} title="Anular cobro" onConfirm={doAnularCobro} testid="anular-cobro" />
    </div>
  );
}

export function FacturaPage() {
  const { id } = useParams();
  const [f, setF] = useState(null);
  const load = () => api.get(`/facturas/${id}`).then((r) => setF(r.data));
  useEffect(() => { setF(null); load(); /* eslint-disable-next-line */ }, [id]);
  if (!f) return null;
  return f.estado === "borrador" ? <BorradorEditor key={f.id + f.modificado} f={f} reload={load} /> : <FacturaEmitida f={f} reload={load} />;
}

export { Totals };
