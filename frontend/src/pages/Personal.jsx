import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Pencil, Trash2, Lock, LockOpen } from "lucide-react";
import { api, errMsg, eur, todayISO, r2 } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { PageHeader, Card, Field, TextInput, NativeSelect, StatusBadge, Money, Empty, Table, Th, Td, ReasonDialog, useList } from "@/components/common";

const DEST = [{ v: "trabajo", l: "Trabajo / obra" }, { v: "lugar", l: "Lugar de trabajo" }, { v: "contrato", l: "Contrato recurrente" }];

function AsignacionesEditor({ value, onChange, coste }) {
  const [trabajos] = useList("/trabajos");
  const [lugares] = useList("/m/lugares");
  const [contratos] = useList("/contratos");
  const opts = {
    trabajo: (trabajos || []).filter((t) => !["cerrado", "anulado"].includes(t.estado)).map((t) => ({ v: t.id, l: `${t.referencia} · ${t.titulo}` })),
    lugar: (lugares || []).map((l) => ({ v: l.id, l: l.nombre })),
    contrato: (contratos || []).map((c) => ({ v: c.id, l: `${c.referencia} · ${c.concepto}` })),
  };
  const upd = (i, patch) => onChange(value.map((a, j) => (j === i ? { ...a, ...patch } : a)));
  const imputado = r2(value.reduce((s, a) => s + (a.modo === "porcentaje" ? (coste * Number(a.valor || 0)) / 100 : Number(a.valor || 0)), 0));
  const exceso = imputado > coste + 0.01;
  return (
    <div className="space-y-2" data-testid="asignaciones-editor">
      {value.map((a, i) => (
        <div key={i} className="grid grid-cols-[150px_1fr_120px_100px_auto] gap-2">
          <NativeSelect testid={`asig-${i}-tipo`} value={a.destino_tipo} onChange={(v) => upd(i, { destino_tipo: v, destino_id: "" })} options={DEST} />
          <NativeSelect testid={`asig-${i}-destino`} value={a.destino_id} onChange={(v) => upd(i, { destino_id: v })} options={opts[a.destino_tipo] || []} placeholder="Seleccione…" />
          <NativeSelect testid={`asig-${i}-modo`} value={a.modo} onChange={(v) => upd(i, { modo: v })} options={[{ v: "porcentaje", l: "Porcentaje %" }, { v: "importe", l: "Importe €/mes" }]} />
          <TextInput data-testid={`asig-${i}-valor`} type="number" step="0.01" value={a.valor ?? ""} onChange={(e) => upd(i, { valor: e.target.value })} />
          <Button type="button" variant="ghost" size="icon" onClick={() => onChange(value.filter((_, j) => j !== i))}><Trash2 /></Button>
        </div>
      ))}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" variant="outline" size="sm" data-testid="asig-add-button" onClick={() => onChange([...value, { destino_tipo: "trabajo", destino_id: "", modo: "porcentaje", valor: value.length ? "" : 100 }])}><Plus /> Añadir destino</Button>
        <span className={`text-[12px] ${exceso ? "text-red-700 font-medium" : "text-slate-500"}`} data-testid="asig-resumen">
          Imputado {eur(imputado)} de {eur(coste)} · Sin imputar {eur(Math.max(0, coste - imputado))}{exceso ? " · supera el coste total" : ""}
        </span>
      </div>
      <p className="text-[11px] text-slate-500">Sin destinos: el coste figura como personal de explotación no imputado. Un destino al 100 %: asignación exclusiva. Varios destinos: compartida.</p>
    </div>
  );
}

const coste = (f, ssd) => {
  const base = r2(Number(f.salario_bruto || 0) + Number(f.complementos || 0) + Number(f.otros_conceptos || 0));
  const pct = f.ss_porcentaje === "" || f.ss_porcentaje == null ? ssd : Number(f.ss_porcentaje);
  return { base, pct, ss: r2((base * pct) / 100), total: r2(base + (base * pct) / 100) };
};

function TrabajadorDialog({ t, onClose, onSaved, ssd }) {
  const [f, setF] = useState(t);
  useEffect(() => setF(t), [t]);
  if (!f) return null;
  const set = (k) => (v) => setF({ ...f, [k]: v?.target ? v.target.value : v });
  const c = coste(f, ssd);
  const save = async () => {
    try {
      const body = { ...f, asignaciones: f.ambito === "central" ? [] : (f.asignaciones || []).map((a) => ({ ...a, valor: Number(a.valor) })) };
      if (f.id) await api.put(`/personal/trabajadores/${f.id}`, body); else await api.post("/personal/trabajadores", body);
      toast.success("Trabajador guardado"); onSaved();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-3xl max-h-[92vh] overflow-y-auto" data-testid="trabajador-dialog">
        <DialogHeader><DialogTitle>{f.id ? "Ficha del trabajador" : "Nuevo trabajador"}</DialogTitle></DialogHeader>
        <div className="grid grid-cols-3 gap-3">
          <Field label="Nombre *"><TextInput data-testid="trab-nombre" value={f.nombre || ""} onChange={set("nombre")} /></Field>
          <Field label="Apellidos" className="col-span-2"><TextInput data-testid="trab-apellidos" value={f.apellidos || ""} onChange={set("apellidos")} /></Field>
          <Field label="DNI/NIE"><TextInput data-testid="trab-nif" value={f.nif || ""} onChange={set("nif")} /></Field>
          <Field label="Nº Seguridad Social"><TextInput value={f.nss || ""} onChange={set("nss")} /></Field>
          <Field label="Teléfono"><TextInput value={f.telefono || ""} onChange={set("telefono")} /></Field>
          <Field label="Fecha de alta *"><TextInput type="date" data-testid="trab-alta" value={f.fecha_alta || ""} onChange={set("fecha_alta")} /></Field>
          <Field label="Fecha de baja"><TextInput type="date" data-testid="trab-baja" value={f.fecha_baja || ""} onChange={set("fecha_baja")} /></Field>
          <Field label="Puesto o función"><TextInput data-testid="trab-puesto" value={f.puesto || ""} onChange={set("puesto")} /></Field>
          <Field label="Ámbito *"><NativeSelect testid="trab-ambito" value={f.ambito} onChange={set("ambito")} options={[{ v: "explotacion", l: "EXPLOTACIÓN" }, { v: "central", l: "CENTRAL (oficina)" }]} /></Field>
          <Field label="Tipo de contrato"><TextInput value={f.tipo_contrato || ""} onChange={set("tipo_contrato")} /></Field>
          <Field label="Jornada"><TextInput value={f.jornada || ""} onChange={set("jornada")} placeholder="Completa, 30 h…" /></Field>
        </div>
        <div className="mt-2 rounded-md border border-slate-200 p-3">
          <div className="text-[12px] font-semibold text-slate-700 mb-2">Retribución mensual (importes fijos; horas extra y variables se introducen en cada mes)</div>
          <div className="grid grid-cols-4 gap-3">
            <Field label="Salario bruto mensual"><TextInput data-testid="trab-bruto" type="number" step="0.01" value={f.salario_bruto ?? ""} onChange={set("salario_bruto")} /></Field>
            <Field label="Complementos"><TextInput data-testid="trab-complementos" type="number" step="0.01" value={f.complementos ?? ""} onChange={set("complementos")} /></Field>
            <Field label="Otros conceptos (prorratas…)"><TextInput data-testid="trab-otros" type="number" step="0.01" value={f.otros_conceptos ?? ""} onChange={set("otros_conceptos")} /></Field>
            <Field label={`% SS empresa (vacío = general ${ssd} %)`}><TextInput data-testid="trab-ss" type="number" step="0.01" value={f.ss_porcentaje ?? ""} onChange={set("ss_porcentaje")} /></Field>
          </div>
          <div className="mt-3 grid grid-cols-3 gap-3 text-[13px] bg-slate-50 rounded p-2" data-testid="trab-coste-estimado">
            <div>Base: <Money v={c.base} /></div><div>SS ({c.pct} %): <Money v={c.ss} /></div><div className="font-semibold">Coste empresa: <Money v={c.total} testid="trab-coste-total" /></div>
          </div>
        </div>
        {f.ambito === "explotacion" ? (
          <div className="mt-2"><div className="text-[12px] font-semibold text-slate-700 mb-2">Asignación del coste</div>
            <AsignacionesEditor value={f.asignaciones || []} onChange={set("asignaciones")} coste={c.total} /></div>
        ) : <p className="text-[12px] text-amber-800 bg-amber-50 border border-amber-200 rounded p-2 mt-2">Personal de CENTRAL: su coste figura solo en gastos generales y no se imputa a trabajos.</p>}
        <Field label="Observaciones" className="mt-2"><Textarea rows={2} className="text-[13px]" value={f.observaciones || ""} onChange={set("observaciones")} /></Field>
        <DialogFooter><Button variant="outline" onClick={onClose}>Cancelar</Button><Button data-testid="trab-save-button" onClick={save} className="bg-[#1e3a5f] hover:bg-[#162c49]">Guardar</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Trabajadores({ ssd }) {
  const [items, reload] = useList("/personal/trabajadores");
  const [sel, setSel] = useState(null);
  const { canWrite } = useAuth();
  return (
    <Card title="Trabajadores" action={canWrite && <Button size="sm" data-testid="trabajador-new-button" onClick={() => setSel({ ambito: "explotacion", fecha_alta: todayISO(), asignaciones: [] })} className="bg-[#1e3a5f] hover:bg-[#162c49]"><Plus /> Nuevo trabajador</Button>}>
      {items && items.length === 0 ? <Empty text="Sin trabajadores" /> : (
        <Table testid="trabajadores-table">
          <thead><tr><Th>Nombre</Th><Th>Puesto</Th><Th>Ámbito</Th><Th>Asignación</Th><Th>Estado</Th><Th right>Bruto + compl.</Th><Th right>SS %</Th><Th right>Coste mensual est.</Th><Th /></tr></thead>
          <tbody>{(items || []).map((t) => (
            <tr key={t.id} className={`hover:bg-slate-50 ${t.activo ? "" : "opacity-60"}`} data-testid={`trabajador-row-${t.id}`}>
              <Td className="font-medium">{t.nombre} {t.apellidos}</Td><Td>{t.puesto}</Td><Td><StatusBadge s={t.ambito} /></Td><Td><StatusBadge s={t.tipo_asignacion} /></Td>
              <Td><StatusBadge s={t.activo ? "activo" : "inactivo"} /></Td>
              <Td right><Money v={(t.salario_bruto || 0) + (t.complementos || 0)} /></Td><Td right>{t.coste_estimado.ss_porcentaje}{t.coste_estimado.ss_origen === "trabajador" ? "*" : ""}</Td>
              <Td right className="font-semibold"><Money v={t.coste_estimado.coste_total} /></Td>
              <Td right>{canWrite && <button data-testid={`trabajador-edit-${t.id}`} onClick={() => setSel({ ...t, ss_porcentaje: t.ss_porcentaje ?? "" })} className="p-1 hover:bg-slate-100 rounded"><Pencil className="h-3.5 w-3.5" /></button>}</Td>
            </tr>))}</tbody>
        </Table>
      )}
      <p className="text-[11px] text-slate-500 mt-2">* % de Seguridad Social propio del trabajador. Los cambios en la ficha no alteran los meses ya cerrados.</p>
      {sel && <TrabajadorDialog t={sel} ssd={ssd} onClose={() => setSel(null)} onSaved={() => { setSel(null); reload(); }} />}
    </Card>
  );
}

function LineaRow({ l, editable, onSaved }) {
  const v = l.variables || {};
  const [d, setD] = useState({ horas_extra_horas: v.horas_extra_horas || "", horas_extra_importe: v.horas_extra_importe || "", otros_variables: v.otros_variables || "", ss_porcentaje: v.ss_porcentaje ?? "" });
  const dirty = JSON.stringify(d) !== JSON.stringify({ horas_extra_horas: v.horas_extra_horas || "", horas_extra_importe: v.horas_extra_importe || "", otros_variables: v.otros_variables || "", ss_porcentaje: v.ss_porcentaje ?? "" });
  const save = async () => { try { await api.put(`/personal/periodos/${l.periodo}/lineas/${l.trabajador_id}`, d); toast.success("Línea actualizada"); onSaved(); } catch (e) { toast.error(errMsg(e)); } };
  const inp = (k, w = "w-20") => editable ? <input data-testid={`linea-${l.trabajador_id}-${k}`} type="number" step="0.01" className={`h-[28px] ${w} rounded border border-slate-200 px-1 text-right text-[12px]`} value={d[k]} onChange={(e) => setD({ ...d, [k]: e.target.value })} /> : (d[k] || "—");
  return (
    <tr data-testid={`linea-row-${l.trabajador_id}`}>
      <Td className="font-medium">{l.nombre}<div className="text-[11px] text-slate-400">{l.puesto}</div></Td>
      <Td><StatusBadge s={l.ambito} /> <StatusBadge s={l.tipo_asignacion} /></Td>
      <Td right><Money v={l.salario_bruto} /></Td><Td right><Money v={l.complementos} /></Td>
      <Td right>{inp("horas_extra_horas", "w-14")}</Td><Td right>{inp("horas_extra_importe")}</Td><Td right>{inp("otros_variables")}</Td>
      <Td right>{editable ? <input data-testid={`linea-${l.trabajador_id}-ss_porcentaje`} type="number" step="0.01" placeholder={String(l.ss_porcentaje)} className="h-[28px] w-16 rounded border border-slate-200 px-1 text-right text-[12px]" value={d.ss_porcentaje} onChange={(e) => setD({ ...d, ss_porcentaje: e.target.value })} /> : `${l.ss_porcentaje} %`}</Td>
      <Td right><Money v={l.ss_importe} /></Td><Td right className="font-semibold"><Money v={l.coste_total} /></Td>
      <Td right><Money v={l.imputado} /></Td><Td right><Money v={l.no_imputado} /></Td>
      <Td right>{editable && dirty && <Button size="sm" data-testid={`linea-${l.trabajador_id}-save`} onClick={save} className="h-7 bg-[#1e3a5f] hover:bg-[#162c49]">Guardar</Button>}</Td>
    </tr>
  );
}

function CostesMensuales() {
  const [mes, setMes] = useState(todayISO().slice(0, 7));
  const [data, reload] = useList(`/personal/periodos/${mes}`);
  const [reabrir, setReabrir] = useState(false);
  const { canWrite, isAdmin } = useAuth();
  const cerrado = data?.cierre?.estado === "cerrado";
  const cerrar = async () => { if (!window.confirm(`¿Cerrar ${mes}? Se guardará una copia histórica de costes y asignaciones.`)) return; try { await api.post(`/personal/periodos/${mes}/cerrar`); toast.success("Periodo cerrado"); reload(); } catch (e) { toast.error(errMsg(e)); } };
  const doReabrir = async (motivo) => { try { await api.post(`/personal/periodos/${mes}/reabrir`, { motivo }); toast.success("Periodo reabierto"); setReabrir(false); reload(); } catch (e) { toast.error(errMsg(e)); } };
  const t = data?.totales;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <TextInput type="month" data-testid="costes-mes" value={mes} onChange={(e) => setMes(e.target.value)} className="w-40" />
        {data && <StatusBadge s={cerrado ? "cerrado" : "abierto"} testid="costes-estado" />}
        {cerrado && <span className="text-[12px] text-slate-500">Cerrado por {data.cierre.cerrado_por} el {new Date(data.cierre.cerrado_en).toLocaleString("es-ES")}</span>}
        <div className="ml-auto flex gap-2">
          {canWrite && !cerrado && <Button data-testid="costes-cerrar-button" onClick={cerrar} className="bg-[#1e3a5f] hover:bg-[#162c49] h-[34px]"><Lock /> Cerrar mes</Button>}
          {isAdmin && cerrado && <Button variant="outline" data-testid="costes-reabrir-button" onClick={() => setReabrir(true)} className="h-[34px]"><LockOpen /> Reabrir</Button>}
        </div>
      </div>
      {t && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3" data-testid="costes-totales">
          {[["Coste total empresa", t.coste_total], ["Explotación", t.explotacion], ["CENTRAL", t.central], ["Seguridad Social", t.ss_importe], ["Explotación no imputado", t.no_imputado]].map(([k, v]) => (
            <div key={k} className="rounded-md border border-slate-300/80 bg-white p-3"><div className="text-[11px] text-slate-500">{k}</div><div className="mt-1 text-[17px] font-semibold"><Money v={v} /></div></div>
          ))}
        </div>
      )}
      <Card>
        {data && data.lineas.length === 0 ? <Empty text="No hay trabajadores de alta en este mes" /> : (
          <Table testid="costes-table">
            <thead><tr><Th>Trabajador</Th><Th>Ámbito / asignación</Th><Th right>Bruto</Th><Th right>Compl.</Th><Th right>HE (h)</Th><Th right>HE €</Th><Th right>Otros var.</Th><Th right>SS %</Th><Th right>SS €</Th><Th right>Coste total</Th><Th right>Imputado</Th><Th right>Sin imputar</Th><Th /></tr></thead>
            <tbody>{(data?.lineas || []).map((l) => <LineaRow key={l.trabajador_id + l.modificado} l={l} editable={canWrite && !cerrado} onSaved={reload} />)}</tbody>
          </Table>
        )}
      </Card>
      <p className="text-[11px] text-slate-500">Mientras el mes está abierto refleja la ficha actual de cada trabajador. Al cerrarlo se congelan importes, % de SS, ámbito y asignaciones: los cambios posteriores no alteran ese mes. El % de SS de esta tabla solo afecta a este mes.</p>
      <ReasonDialog open={reabrir} onOpenChange={setReabrir} title={`Reabrir ${mes}`} description="Quedará constancia en el registro de auditoría." onConfirm={doReabrir} testid="reabrir-periodo" />
    </div>
  );
}

function InformePersonal() {
  const y = todayISO().slice(0, 4);
  const [desde, setDesde] = useState(`${y}-01`);
  const [hasta, setHasta] = useState(todayISO().slice(0, 7));
  const [d] = useList(`/personal/informe?desde=${desde}&hasta=${hasta}`);
  const r = d?.resumen;
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <Field label="Desde"><TextInput type="month" data-testid="inf-pers-desde" value={desde} onChange={(e) => setDesde(e.target.value)} className="w-40" /></Field>
        <Field label="Hasta"><TextInput type="month" data-testid="inf-pers-hasta" value={hasta} onChange={(e) => setHasta(e.target.value)} className="w-40" /></Field>
      </div>
      {d?.periodos_abiertos?.length > 0 && <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-[12px] text-amber-900" data-testid="inf-pers-abiertos">Meses sin cerrar (importes provisionales): {d.periodos_abiertos.join(", ")}</div>}
      {r && (
        <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-3" data-testid="inf-pers-resumen">
          {[["Coste total de personal", r.coste_total], ["Salarios", r.salarios_total], ["Complementos y HE", r.complementos_he_total], ["Seguridad Social", r.ss_total], ["Explotación asignado", r.explotacion_exclusivo], ["Explotación compartido", r.explotacion_compartido], ["Explotación no imputado", r.explotacion_no_imputado], ["CENTRAL", r.central_total]].map(([k, v]) => (
            <div key={k} className="rounded-md border border-slate-300/80 bg-white p-3"><div className="text-[11px] text-slate-500">{k}</div><div className="mt-1 text-[16px] font-semibold"><Money v={v} /></div></div>
          ))}
        </div>
      )}
      <Card title="Coste por trabajador">
        {d && d.por_trabajador.length === 0 ? <Empty /> : (
          <Table testid="inf-pers-trabajador">
            <thead><tr><Th>Trabajador</Th><Th>Ámbito</Th><Th right>Meses</Th><Th right>Salario</Th><Th right>Complementos</Th><Th right>Horas extra</Th><Th right>Otros</Th><Th right>SS</Th><Th right>Coste total</Th><Th right>Imputado</Th><Th right>No imputado</Th></tr></thead>
            <tbody>{(d?.por_trabajador || []).map((t) => (
              <tr key={t.trabajador_id}><Td className="font-medium">{t.nombre}</Td><Td><StatusBadge s={t.ambito} /></Td><Td right>{t.meses}</Td><Td right><Money v={t.salario_bruto} /></Td><Td right><Money v={t.complementos} /></Td><Td right><Money v={t.horas_extra_importe} /></Td><Td right><Money v={t.otros_conceptos} /></Td><Td right><Money v={t.ss_importe} /></Td><Td right className="font-semibold"><Money v={t.coste_total} /></Td><Td right><Money v={t.imputado} /></Td><Td right><Money v={t.no_imputado} /></Td></tr>
            ))}</tbody>
          </Table>
        )}
      </Card>
      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Distribución del coste entre destinos">
          {d && d.por_destino.length === 0 ? <Empty text="Sin imputaciones" /> : (
            <Table testid="inf-pers-destino">
              <thead><tr><Th>Destino</Th><Th>Tipo</Th><Th>Trabajadores</Th><Th right>Importe</Th></tr></thead>
              <tbody>{(d?.por_destino || []).map((x, i) => <tr key={i}><Td className="font-medium">{x.destino_nombre}</Td><Td>{x.destino_tipo}</Td><Td className="text-[12px]">{x.trabajadores.join(", ")}</Td><Td right><Money v={x.importe} /></Td></tr>)}</tbody>
            </Table>
          )}
        </Card>
        <Card title="Coste mensual">
          <Table testid="inf-pers-mes">
            <thead><tr><Th>Mes</Th><Th right>Explotación</Th><Th right>CENTRAL</Th><Th right>SS</Th><Th right>Total</Th></tr></thead>
            <tbody>{(d?.por_mes || []).map((m) => <tr key={m.periodo}><Td>{m.periodo.slice(5)}/{m.periodo.slice(0, 4)}</Td><Td right><Money v={m.explotacion} /></Td><Td right><Money v={m.central} /></Td><Td right><Money v={m.ss_importe} /></Td><Td right className="font-semibold"><Money v={m.coste_total} /></Td></tr>)}</tbody>
          </Table>
        </Card>
      </div>
    </div>
  );
}

export default function PersonalPage() {
  const { user } = useAuth();
  const [emp] = useList("/empresa");
  const ssd = Number(emp?.ss_porcentaje || 0);
  const allowed = user?.rol === "admin" || user?.ver_datos_sensibles;
  return (
    <div className="fade-in">
      <PageHeader title="Personal" subtitle={`Fichas, costes laborales e imputación · SS general de la empresa: ${ssd} % (Configuración)`} />
      {!allowed ? (
        <Card><Empty text="Su usuario no tiene acceso a datos salariales ni personales. Solicítelo al administrador." /></Card>
      ) : (
        <Tabs defaultValue="trabajadores">
          <TabsList>
            <TabsTrigger value="trabajadores" data-testid="tab-trabajadores">Trabajadores</TabsTrigger>
            <TabsTrigger value="costes" data-testid="tab-costes">Costes mensuales y cierre</TabsTrigger>
            <TabsTrigger value="informe" data-testid="tab-informe-personal">Informe de personal</TabsTrigger>
          </TabsList>
          <TabsContent value="trabajadores" className="mt-4"><Trabajadores ssd={ssd} /></TabsContent>
          <TabsContent value="costes" className="mt-4"><CostesMensuales /></TabsContent>
          <TabsContent value="informe" className="mt-4"><InformePersonal /></TabsContent>
        </Tabs>
      )}
    </div>
  );
}
