import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Plus, Pencil, Paperclip, Ban } from "lucide-react";
import { api, errMsg, fdate, todayISO, CAT_LABEL, r2, API } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { PageHeader, Card, Field, NativeSelect, TextInput, StatusBadge, Money, Empty, Table, Th, Td, ReasonDialog, useList } from "@/components/common";
import { LeerFacturaButton, LecturaPanel, prefillDesdeLectura } from "@/components/LecturaFactura";

const TRAT = [
  { v: "sujeto", l: "Con IVA (indicar tipo)" }, { v: "exento", l: "Exento de IVA" }, { v: "no_sujeto", l: "No sujeto a IVA" },
  { v: "isp", l: "Inversión del sujeto pasivo" }, { v: "sin_iva", l: "Sin IVA (tasas, nóminas…)" }, { v: "suplido", l: "Suplido" },
];

export function calcGasto(g) {
  const total = r2(g.total);
  const trat = g.tratamiento_iva || "sujeto";
  const tipo = ["sujeto", "isp"].includes(trat) ? Number(g.tipo_iva || 0) : 0;
  const ded = !!g.deducible && ["sujeto", "isp"].includes(trat);
  if (trat === "sujeto") { const base = r2(total / (1 + tipo / 100)); const cuota = r2(total - base); return { base, cuota, coste: ded ? base : total }; }
  if (trat === "isp") { const cuota = r2((total * tipo) / 100); return { base: total, cuota, coste: ded ? total : r2(total + cuota) }; }
  return { base: total, cuota: 0, coste: total };
}

function GastoForm({ g, setG, ambito, cats }) {
  const [trabajos] = useList("/trabajos");
  const [pres] = useList("/presupuestos?estado=aprobado");
  const [contratos] = useList("/contratos");
  const [proveedores] = useList("/m/proveedores");
  const set = (k) => (v) => setG({ ...g, [k]: v?.target ? (v.target.type === "checkbox" ? v.target.checked : v.target.value) : v });
  const c = calcGasto(g);
  return (
    <div className="grid grid-cols-2 gap-3">
      <Field label="Fecha *"><TextInput type="date" data-testid="gasto-fecha" value={g.fecha || ""} onChange={set("fecha")} /></Field>
      <Field label="Nº justificante"><TextInput value={g.numero_justificante || ""} onChange={set("numero_justificante")} /></Field>
      <Field label="Proveedor registrado"><NativeSelect testid="gasto-proveedor" value={g.proveedor_id} onChange={set("proveedor_id")} options={(proveedores || []).map((p) => ({ v: p.id, l: p.nombre }))} placeholder="—" /></Field>
      <Field label="…o nombre del proveedor"><TextInput data-testid="gasto-proveedor-nombre" value={g.proveedor_nombre || ""} onChange={set("proveedor_nombre")} disabled={!!g.proveedor_id} /></Field>
      <Field label="Concepto *" className="col-span-2"><TextInput data-testid="gasto-concepto" value={g.concepto || ""} onChange={set("concepto")} /></Field>
      <Field label="Categoría *"><NativeSelect testid="gasto-categoria" value={g.categoria} onChange={set("categoria")} options={(cats || []).map((k) => ({ v: k, l: CAT_LABEL[k] }))} /></Field>
      <Field label="Importe total del justificante *"><TextInput data-testid="gasto-total" type="number" step="0.01" value={g.total ?? ""} onChange={set("total")} /></Field>
      <Field label="Tratamiento del IVA"><NativeSelect testid="gasto-tratamiento" value={g.tratamiento_iva} onChange={set("tratamiento_iva")} options={TRAT} /></Field>
      {["sujeto", "isp"].includes(g.tratamiento_iva) ? (
        <div className="grid grid-cols-2 gap-2">
          <Field label="Tipo IVA %"><NativeSelect testid="gasto-tipo-iva" value={g.tipo_iva} onChange={(v) => setG({ ...g, tipo_iva: Number(v) })} options={[21, 10, 5, 4, 0].map((t) => ({ v: t, l: `${t}%` }))} /></Field>
          <Field label="¿Deducible?"><label className="flex h-[34px] items-center gap-2 text-[13px]"><input data-testid="gasto-deducible" type="checkbox" checked={!!g.deducible} onChange={set("deducible")} /> Sí</label></Field>
        </div>
      ) : <div />}
      <div className="col-span-2 grid grid-cols-3 gap-2 rounded-md bg-slate-50 border border-slate-200 p-3 text-[13px]" data-testid="gasto-calculo">
        <div><div className="text-[11px] text-slate-500">Base imponible</div><Money v={c.base} testid="gasto-calc-base" /></div>
        <div><div className="text-[11px] text-slate-500">{g.tratamiento_iva === "isp" ? "IVA autoliquidado" : "Cuota IVA"}</div><Money v={c.cuota} testid="gasto-calc-cuota" /></div>
        <div><div className="text-[11px] text-slate-500">Coste para la empresa</div><Money v={c.coste} className="font-semibold" testid="gasto-calc-coste" /></div>
      </div>
      {ambito === "explotacion" && (
        <>
          <Field label="Trabajo u obra"><NativeSelect testid="gasto-trabajo" value={g.trabajo_id} onChange={(v) => setG({ ...g, trabajo_id: v, presupuesto_id: "" })} options={(trabajos || []).map((t) => ({ v: t.id, l: `${t.referencia} · ${t.titulo}` }))} placeholder="General de explotación" /></Field>
          <Field label="…o presupuesto aprobado"><NativeSelect testid="gasto-presupuesto" disabled={!!g.trabajo_id} value={g.presupuesto_id} onChange={set("presupuesto_id")} options={(pres || []).map((p) => ({ v: p.id, l: `${p.numero} · ${p.cliente_nombre}` }))} placeholder="—" /></Field>
          <Field label="Contrato recurrente" className="col-span-2"><NativeSelect testid="gasto-contrato" value={g.contrato_id} onChange={set("contrato_id")} options={(contratos || []).map((c) => ({ v: c.id, l: `${c.referencia} · ${c.cliente_nombre} · ${c.concepto}` }))} placeholder="—" /></Field>
        </>
      )}
      <Field label="Estado del pago"><NativeSelect testid="gasto-estado-pago" value={g.estado_pago} onChange={set("estado_pago")} options={[{ v: "pagado", l: "Pagado" }, { v: "pendiente", l: "Pendiente de pago" }]} /></Field>
      {g.estado_pago === "pagado" ? <Field label="Fecha de pago"><TextInput type="date" value={g.fecha_pago || ""} onChange={set("fecha_pago")} /></Field> : <div />}
      <Field label="Observaciones" className="col-span-2"><Textarea rows={2} className="text-[13px]" value={g.observaciones || ""} onChange={set("observaciones")} /></Field>
    </div>
  );
}

export default function GastosPage({ ambito = "explotacion" }) {
  const central = ambito === "central";
  const [mes, setMes] = useState(todayISO().slice(0, 7));
  const [y, m] = mes.split("-").map(Number);
  const q = mes ? `&desde=${mes}-01&hasta=${mes}-${new Date(y, m, 0).getDate()}` : "";
  const [items, reload] = useList(`/gastos?ambito=${ambito}${q}`);
  const [cats] = useList("/gastos/categorias");
  const [open, setOpen] = useState(false);
  const [g, setG] = useState({});
  const [anular, setAnular] = useState(null);
  const [lectura, setLectura] = useState(null);
  const [altaProv, setAltaProv] = useState(true);
  const [dividir, setDividir] = useState(true);
  const [hechos, setHechos] = useState(0);
  const { canWrite } = useAuth();
  const [params, setParams] = useSearchParams();
  const catList = cats?.[ambito] || [];
  const blank = () => ({ fecha: todayISO(), tratamiento_iva: "sujeto", tipo_iva: 21, deducible: true, estado_pago: "pagado", ambito, categoria: catList[0] });
  useEffect(() => {
    const t = params.get("trabajo");
    if (t && cats) { setG({ ...blank(), trabajo_id: t }); setOpen(true); setParams({}); }
    // eslint-disable-next-line
  }, [params, cats]);
  const onLeida = (r) => { setLectura(r); setAltaProv(true); setDividir(true); setHechos(0); setG(prefillDesdeLectura(r, blank())); setOpen(true); };
  const closeDialog = (v) => {
    if (!v && lectura && !g.id) api.delete(`/gastos/leer-factura/${lectura.archivo_id}`).catch(() => {});
    if (!v) setLectura(null);
    setOpen(v);
  };
  const save = async () => {
    try {
      let body = { ...g, ambito, total: Number(g.total) };
      if (g.id) await api.put(`/gastos/${g.id}`, body);
      else {
        const d = lectura?.datos || {};
        if (lectura && altaProv && !body.proveedor_id && d.proveedor_nombre) {
          const p = await api.post("/m/proveedores", { nombre: body.proveedor_nombre || d.proveedor_nombre, nif: d.proveedor_nif || "", direccion: d.proveedor_direccion || "" });
          body = { ...body, proveedor_id: p.data.id };
          setG((prev) => ({ ...prev, proveedor_id: p.data.id }));
          setAltaProv(false);
        }
        if (lectura) body.lectura = { origen: lectura.origen, archivo: lectura.nombre };
        const des = (d.desglose || []).filter((x) => x.base != null);
        if (lectura && dividir && des.length > 1) {
          for (const [i, x] of des.entries()) {
            if (i < hechos) continue;
            await api.post("/gastos", { ...body, archivo_id: i === 0 ? body.archivo_id : undefined, total: Number(((x.base || 0) + (x.cuota || 0)).toFixed(2)),
              tipo_iva: Number(x.tipo_iva), tratamiento_iva: Number(x.tipo_iva) === 0 && d.exenta ? "exento" : body.tratamiento_iva, concepto: `${body.concepto} (IVA ${x.tipo_iva}%)` });
            setHechos(i + 1);
          }
        } else await api.post("/gastos", body);
      }
      toast.success("Gasto guardado"); setLectura(null); setHechos(0); setOpen(false); reload();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const upload = async (gid, file) => {
    const fd = new FormData(); fd.append("file", file);
    try { await api.post(`/gastos/${gid}/adjuntos`, fd); toast.success("Justificante adjuntado"); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  const openFile = async (aid) => { const r = await api.get(`/archivos/${aid}`, { responseType: "blob" }); window.open(URL.createObjectURL(r.data), "_blank"); };
  const doAnular = async (motivo) => { try { await api.post(`/gastos/${anular}/anular`, { motivo }); toast.success("Gasto anulado"); setAnular(null); reload(); } catch (e) { toast.error(errMsg(e)); } };
  const tot = (k) => r2((items || []).reduce((s, x) => s + (x[k] || 0), 0));
  const pend = r2((items || []).filter((x) => x.estado_pago === "pendiente").reduce((s, x) => s + x.total, 0));
  return (
    <div className="fade-in">
      <PageHeader title={central ? "CENTRAL · Gastos generales" : "Gastos de explotación"}
        subtitle={central ? "Estructura de oficina central. No se imputan a trabajos individuales." : "Introduzca el total del justificante: la base y el IVA se calculan solos."}>
        <TextInput type="month" data-testid="gastos-mes" value={mes} onChange={(e) => setMes(e.target.value)} className="w-40" />
        {canWrite && <LeerFacturaButton onLeida={onLeida} />}
        {canWrite && <Button data-testid="gasto-new-button" onClick={() => { setLectura(null); setG(blank()); setOpen(true); }} className="bg-[#1e3a5f] hover:bg-[#162c49] h-[34px]"><Plus /> Nuevo gasto</Button>}
      </PageHeader>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-4" data-testid="gastos-resumen">
        {[["Total justificantes", tot("total")], ["Base imponible", tot("base")], ["IVA deducible", tot("iva_deducible")], ["Coste (incl. IVA no deducible)", tot("coste")], ["Pendiente de pago", pend]].map(([k, v]) => (
          <div key={k} className="rounded-md border border-slate-300/80 bg-white p-3"><div className="text-[11px] text-slate-500">{k}</div><div className="mt-1 text-[17px] font-semibold"><Money v={v} /></div></div>
        ))}
      </div>
      <Card>
        {items && items.length === 0 ? <Empty text="Sin gastos en el periodo" /> : (
          <Table testid="gastos-table">
            <thead><tr><Th>Fecha</Th><Th>Proveedor</Th><Th>Concepto</Th><Th>Categoría</Th>{!central && <Th>Imputado a</Th>}<Th>IVA</Th><Th>Pago</Th><Th right>Total</Th><Th right>Coste</Th><Th /></tr></thead>
            <tbody>{(items || []).map((x) => (
              <tr key={x.id} className="hover:bg-slate-50" data-testid={`gasto-row-${x.id}`}>
                <Td>{fdate(x.fecha)}</Td><Td>{x.proveedor_nombre || "—"}</Td><Td>{x.concepto}</Td><Td>{CAT_LABEL[x.categoria]}</Td>
                {!central && <Td className="text-[12px]">{x.trabajo_referencia || x.presupuesto_numero || x.contrato_referencia || <span className="text-slate-400">General</span>}</Td>}
                <Td className="text-[12px]">{x.tratamiento_iva === "sujeto" ? `${x.tipo_iva}% ${x.deducible ? "ded." : "no ded."}` : TRAT.find((t) => t.v === x.tratamiento_iva)?.l}</Td>
                <Td><StatusBadge s={x.estado_pago} /></Td><Td right><Money v={x.total} /></Td><Td right className="font-medium"><Money v={x.coste} /></Td>
                <Td right>
                  <div className="flex justify-end gap-1 items-center">
                    {(x.adjuntos || []).map((a) => <button key={a.id} title={a.nombre} onClick={() => openFile(a.id)} className="p-1 text-[#1e3a5f]"><Paperclip className="h-3.5 w-3.5" /></button>)}
                    {canWrite && <label className="p-1 cursor-pointer text-slate-500 hover:text-slate-800" title="Adjuntar justificante"><input data-testid={`gasto-upload-${x.id}`} type="file" className="hidden" onChange={(e) => e.target.files[0] && upload(x.id, e.target.files[0])} /><Plus className="h-3.5 w-3.5" /></label>}
                    {canWrite && <button data-testid={`gasto-edit-${x.id}`} onClick={() => { setG(x); setOpen(true); }} className="p-1 hover:bg-slate-100 rounded"><Pencil className="h-3.5 w-3.5" /></button>}
                    {canWrite && <button data-testid={`gasto-anular-${x.id}`} onClick={() => setAnular(x.id)} className="p-1 text-red-700 hover:bg-red-50 rounded"><Ban className="h-3.5 w-3.5" /></button>}
                  </div>
                </Td>
              </tr>))}</tbody>
          </Table>
        )}
      </Card>
      <p className="text-[11px] text-slate-400 mt-2">Los justificantes adjuntos se guardan en la base de datos local y se incluyen en las copias de seguridad.</p>
      <Dialog open={open} onOpenChange={closeDialog}>
        <DialogContent className="max-w-2xl max-h-[92vh] overflow-y-auto" data-testid="gasto-dialog">
          <DialogHeader><DialogTitle>{g.id ? "Editar gasto" : lectura ? "Revisar factura leída" : "Nuevo gasto"}{central ? " · CENTRAL" : ""}</DialogTitle></DialogHeader>
          {lectura && !g.id && <LecturaPanel lectura={lectura} altaProv={altaProv} setAltaProv={setAltaProv} dividir={dividir} setDividir={setDividir} />}
          <GastoForm g={g} setG={setG} ambito={ambito} cats={catList} />
          <DialogFooter><Button variant="outline" onClick={() => closeDialog(false)}>Cancelar</Button><Button data-testid="gasto-save-button" onClick={save} className="bg-[#1e3a5f] hover:bg-[#162c49]">Guardar</Button></DialogFooter>
        </DialogContent>
      </Dialog>
      <ReasonDialog open={!!anular} onOpenChange={() => setAnular(null)} title="Anular gasto" description="El gasto se conserva en el historial como anulado." onConfirm={doAnular} testid="anular-gasto" />
    </div>
  );
}
