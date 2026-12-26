import { useState } from "react";
import { FileDown, FileSpreadsheet } from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from "recharts";
import { toast } from "sonner";
import { api, eur, todayISO, monthRange, errMsg, fdate } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { PageHeader, Card, Field, TextInput, StatusBadge, Money, Empty, Table, Th, Td, useList } from "@/components/common";

const pct = (v) => (v === null || v === undefined ? "—" : `${v.toLocaleString("es-ES", { maximumFractionDigits: 1 })} %`);

async function exportar(tipo, desde, hasta, formato) {
  try {
    const r = await api.get(`/informes/export/${tipo}`, { params: { desde, hasta, formato }, responseType: "blob" });
    const url = URL.createObjectURL(r.data);
    if (formato === "pdf") window.open(url, "_blank");
    else { const a = document.createElement("a"); a.href = url; a.download = `${tipo}_${desde}_${hasta}.xlsx`; a.click(); }
  } catch (e) { toast.error(errMsg(e)); }
}

const ExportBtns = ({ tipo, desde, hasta }) => (
  <div className="flex gap-2">
    <Button size="sm" variant="outline" data-testid={`export-${tipo}-pdf`} onClick={() => exportar(tipo, desde, hasta, "pdf")}><FileDown /> PDF</Button>
    <Button size="sm" variant="outline" data-testid={`export-${tipo}-xlsx`} onClick={() => exportar(tipo, desde, hasta, "xlsx")}><FileSpreadsheet /> Excel</Button>
  </div>
);

function Periodo({ p, setP, testid = "periodo" }) {
  const hoy = todayISO();
  const y = hoy.slice(0, 4);
  const q = Math.floor((Number(hoy.slice(5, 7)) - 1) / 3);
  const quick = [
    ["Mes actual", monthRange(hoy.slice(0, 7))],
    ["Trimestre", { desde: `${y}-${String(q * 3 + 1).padStart(2, "0")}-01`, hasta: monthRange(`${y}-${String(q * 3 + 3).padStart(2, "0")}`).hasta }],
    ["Año en curso", { desde: `${y}-01-01`, hasta: `${y}-12-31` }],
    ["Año anterior", { desde: `${y - 1}-01-01`, hasta: `${y - 1}-12-31` }],
  ];
  return (
    <div className="flex flex-wrap items-end gap-2">
      <Field label="Mes desde"><TextInput type="month" data-testid={`${testid}-mes-desde`} value={p.desde.slice(0, 7)} onChange={(e) => e.target.value && setP({ ...p, desde: `${e.target.value}-01` })} className="w-40" /></Field>
      <Field label="Mes hasta"><TextInput type="month" data-testid={`${testid}-mes-hasta`} value={p.hasta.slice(0, 7)} onChange={(e) => e.target.value && setP({ ...p, hasta: monthRange(e.target.value).hasta })} className="w-40" /></Field>
      <Field label="o fechas concretas"><div className="flex gap-1">
        <TextInput type="date" data-testid={`${testid}-desde`} value={p.desde} onChange={(e) => e.target.value && setP({ ...p, desde: e.target.value })} className="w-36" />
        <TextInput type="date" data-testid={`${testid}-hasta`} value={p.hasta} onChange={(e) => e.target.value && setP({ ...p, hasta: e.target.value })} className="w-36" />
      </div></Field>
      {quick.map(([l, v]) => <Button key={l} size="sm" variant="ghost" className="h-[34px]" onClick={() => setP(v)}>{l}</Button>)}
    </div>
  );
}

const Line = ({ l, v, bold, big, tone, testid, indent }) => (
  <div className={`flex justify-between py-1.5 border-b border-slate-100 text-[13px] ${bold ? "font-semibold" : ""} ${big ? "text-[15px] bg-slate-50 px-2 -mx-2" : ""} ${indent ? "pl-4" : ""}`}>
    <span>{l}</span><Money v={v} testid={testid} className={tone && v < 0 ? "text-red-700" : tone ? "text-emerald-700" : ""} />
  </div>
);

function General({ p }) {
  const [d] = useList(`/informes/general?desde=${p.desde}&hasta=${p.hasta}`);
  if (!d) return null;
  return (
    <div className="grid lg:grid-cols-[1fr_360px] gap-4">
      <Card title="Cuenta de resultados de gestión" action={<ExportBtns tipo="general" {...p} />} testid="informe-general">
        <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mt-1">A. Ingresos de explotación</div>
        <Line indent l="Facturación de trabajos y obras" v={d.A.trabajos} /><Line indent l="Facturación de servicios continuados" v={d.A.continuados} /><Line indent l="Otros ingresos de explotación" v={d.A.otros} />
        <Line bold l="Total ingresos" v={d.A.total} testid="gen-a-total" />
        <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mt-4">B. Gastos directos de explotación</div>
        <Line indent l="Materiales y suministros" v={d.B.materiales} /><Line indent l="Subcontrataciones" v={d.B.subcontratas} /><Line indent l="Otros gastos directos" v={d.B.otros} />
        <Line bold l="Total gastos directos" v={d.B.total} testid="gen-b-total" />
        <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mt-4">C. Costes de personal de explotación</div>
        <Line indent l="Personal asignado a trabajos" v={d.C.asignado} /><Line indent l="Personal compartido" v={d.C.compartido} /><Line indent l="Personal no asignado a trabajos concretos" v={d.C.no_asignado} />
        <Line bold l="Total personal de explotación" v={d.C.total} testid="gen-c-total" />
        <div className="mt-3"><Line big bold tone l={`D. Resultado de explotación antes de gastos generales (${pct(d.margen_explotacion)})`} v={d.D} testid="gen-d" /></div>
        <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mt-4">E. Gastos generales y CENTRAL</div>
        <Line indent l="Personal de oficina central" v={d.E.personal_central} /><Line indent l="Alquileres y suministros" v={d.E.alquileres} /><Line indent l="Gastos administrativos" v={d.E.administrativos} /><Line indent l="Otros gastos generales" v={d.E.otros} />
        <Line bold l="Total gastos generales" v={d.E.total} testid="gen-e-total" />
        <div className="mt-3"><Line big bold tone l={`F. Resultado final de la empresa (${pct(d.margen_final)})`} v={d.F} testid="gen-f" /></div>
        <p className="text-[11px] text-slate-500 mt-3">Importes sin IVA. El IVA deducible no es coste; el no deducible sí. Cada coste de personal se cuenta una sola vez.</p>
      </Card>
      <div className="space-y-4">
        <Card title="Tesorería (no afecta al resultado)" testid="informe-tesoreria">
          <Line l="Facturado (IVA incluido)" v={d.tesoreria.facturado_con_iva} /><Line l="Cobrado en el periodo" v={d.tesoreria.cobrado} />
          <Line l="Pendiente de cobro (total)" v={d.tesoreria.pendiente_cobro} /><Line l="Gastos pagados" v={d.tesoreria.gastos_pagados} /><Line l="Gastos pendientes de pago" v={d.tesoreria.gastos_pendientes} />
        </Card>
        {d.personal_meses_abiertos.length > 0 && <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-[12px] text-amber-900">Meses de personal sin cerrar (provisionales): {d.personal_meses_abiertos.join(", ")}</div>}
      </div>
    </div>
  );
}

function Rows({ tipo, p, cols, title, testid }) {
  const [d] = useList(`/informes/${tipo}?desde=${p.desde}&hasta=${p.hasta}`);
  return (
    <Card title={title} action={<ExportBtns tipo={tipo} {...p} />} testid={testid}>
      {d && d.filas.length === 0 ? <Empty text="Sin actividad en el periodo" /> : (
        <Table testid={`${testid}-table`}>
          <thead><tr>{cols.map((c) => <Th key={c[0]} right={c[2]}>{c[0]}</Th>)}</tr></thead>
          <tbody>
            {(d?.filas || []).map((r, i) => <tr key={r.id || r.mes || r.categoria || i} className="hover:bg-slate-50">{cols.map((c) => <Td key={c[0]} right={c[2]}>{c[1](r)}</Td>)}</tr>)}
            {d && <tr className="font-semibold bg-slate-50">{cols.map((c, i) => <Td key={c[0]} right={c[2]}>{i === 0 ? "TOTAL" : c[3] && d.totales[c[3]] !== undefined ? <Money v={d.totales[c[3]]} /> : ""}</Td>)}</tr>}
          </tbody>
        </Table>
      )}
    </Card>
  );
}

const M = (k) => [(r) => <Money v={r[k]} />, true, k];
const res = ["Resultado", (r) => <Money v={r.resultado} className="font-semibold" />, true, "resultado"];
const margen = ["Margen", (r) => pct(r.margen), true];

function Iva({ p }) {
  const [d] = useList(`/informes/iva?desde=${p.desde}&hasta=${p.hasta}`);
  if (!d) return null;
  const t = d.totales;
  const R = ({ l, b, c, bold }) => (
    <tr className={bold ? "font-semibold bg-slate-50" : ""}><Td>{l}</Td><Td right>{b === undefined ? "" : <Money v={b} />}</Td><Td right><Money v={c} /></Td></tr>
  );
  return (
    <div className="grid lg:grid-cols-[1fr_380px] gap-4">
      <Card title="Liquidación de IVA del periodo" action={<ExportBtns tipo="iva" {...p} />} testid="informe-iva">
        <Table testid="iva-table">
          <thead><tr><Th>Concepto</Th><Th right>Base</Th><Th right>Cuota</Th></tr></thead>
          <tbody>
            <tr><Td className="text-[11px] font-semibold uppercase text-slate-500">IVA devengado (repercutido)</Td><Td /><Td /></tr>
            {d.repercutido.map((x) => <R key={x.clave} l={`Facturas emitidas al ${x.clave}`} b={x.base} c={x.cuota} />)}
            {d.isp_recibidas.map((x) => <R key={x.clave + x.tipo_iva} l={`Autorepercusión inversión del sujeto pasivo (${x.tipo_iva} %)`} b={x.base} c={x.cuota} />)}
            <R bold l="Total IVA devengado" c={t.total_devengado} />
            <tr><Td className="text-[11px] font-semibold uppercase text-slate-500">IVA deducible (soportado)</Td><Td /><Td /></tr>
            {d.deducible.map((x) => <R key={x.clave} l={`Facturas recibidas ${x.clave}`} b={x.base} c={x.cuota} />)}
            <R bold l="Total IVA deducible" c={t.deducible} />
          </tbody>
        </Table>
        <div className={`mt-4 rounded-md border p-3 flex justify-between items-center ${t.resultado > 0 ? "border-amber-300 bg-amber-50" : "border-emerald-300 bg-emerald-50"}`} data-testid="iva-resultado">
          <span className="font-semibold text-[14px]">{t.resultado > 0 ? "Resultado: a ingresar" : t.resultado < 0 ? "Resultado: a compensar o devolver" : "Sin cuota"}</span>
          <Money v={Math.abs(t.resultado)} className="text-[18px] font-semibold" testid="iva-resultado-importe" />
        </div>
        <p className="text-[11px] text-slate-500 mt-2">IVA soportado no deducible (es coste y no se recupera): {eur(t.no_deducible)}. Facturas emitidas: {d.num_emitidas} · recibidas/justificantes: {d.num_recibidas}. Las facturas anuladas no computan. Cálculo orientativo para preparar el modelo 303; revíselo con su asesor.</p>
      </Card>
      <div className="space-y-4">
        <Card title="Detalle mensual" testid="iva-mensual">
          <Table>
            <thead><tr><Th>Mes</Th><Th right>Devengado</Th><Th right>Deducible</Th><Th right>Resultado</Th></tr></thead>
            <tbody>{d.por_mes.map((m) => <tr key={m.mes}><Td>{m.mes.slice(5)}/{m.mes.slice(0, 4)}</Td><Td right><Money v={m.repercutido} /></Td><Td right><Money v={m.deducible} /></Td><Td right className="font-semibold"><Money v={m.resultado} /></Td></tr>)}</tbody>
          </Table>
        </Card>
        {d.otras_emitidas.length > 0 && (
          <Card title="Emitidas sin IVA repercutido">
            {d.otras_emitidas.map((x) => <div key={x.clave} className="flex justify-between text-[13px] py-1"><span>{x.clave}</span><Money v={x.base} /></div>)}
          </Card>
        )}
      </div>
    </div>
  );
}

function Mensual({ p }) {
  const [d] = useList(`/informes/mensual?desde=${p.desde}&hasta=${p.hasta}`);
  return (
    <div className="space-y-4">
      <Card title="Evolución de facturación y gastos">
        <div className="h-[260px]" data-testid="informe-mensual-chart">
          <ResponsiveContainer>
            <BarChart data={(d?.filas || []).map((r) => ({ ...r, gastos: r.gastos_directos + r.personal_explotacion + r.central }))}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="mes" fontSize={11} tickFormatter={(m) => `${m.slice(5)}/${m.slice(2, 4)}`} />
              <YAxis fontSize={11} tickFormatter={(v) => v.toLocaleString("es-ES", { maximumFractionDigits: 0 })} width={70} />
              <Tooltip formatter={(v) => eur(v)} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar dataKey="facturado" name="Facturado" fill="#1e3a5f" />
              <Bar dataKey="cobrado" name="Cobrado" fill="#0d9488" />
              <Bar dataKey="gastos" name="Gastos + personal" fill="#d97706" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <Rows tipo="mensual" p={p} title="Resumen mensual de ingresos y gastos" testid="informe-mensual" cols={[["Mes", (r) => `${r.mes.slice(5)}/${r.mes.slice(0, 4)}`], ["Facturado", ...M("facturado")], ["Cobrado", ...M("cobrado")], ["Gastos directos", ...M("gastos_directos")], ["Personal expl.", ...M("personal_explotacion")], ["CENTRAL", ...M("central")], ["Res. explotación", ...M("resultado_explotacion")], res]} />
    </div>
  );
}

function Comparativa() {
  const y = Number(todayISO().slice(0, 4));
  const [p1, setP1] = useState({ desde: `${y}-01-01`, hasta: `${y}-12-31` });
  const [p2, setP2] = useState({ desde: `${y - 1}-01-01`, hasta: `${y - 1}-12-31` });
  const [a] = useList(`/informes/general?desde=${p1.desde}&hasta=${p1.hasta}`);
  const [b] = useList(`/informes/general?desde=${p2.desde}&hasta=${p2.hasta}`);
  const rows = [["Total ingresos", (d) => d.A.total], ["Gastos directos", (d) => d.B.total], ["Personal de explotación", (d) => d.C.total], ["D. Resultado de explotación", (d) => d.D], ["Gastos generales y CENTRAL", (d) => d.E.total], ["F. Resultado final", (d) => d.F], ["Cobrado", (d) => d.tesoreria.cobrado]];
  return (
    <Card title="Comparativa entre periodos" testid="informe-comparativa">
      <div className="grid md:grid-cols-2 gap-4 mb-4"><div><div className="text-[12px] font-semibold mb-1">Periodo 1</div><Periodo p={p1} setP={setP1} testid="comp1" /></div><div><div className="text-[12px] font-semibold mb-1">Periodo 2</div><Periodo p={p2} setP={setP2} testid="comp2" /></div></div>
      {a && b && (
        <Table testid="comparativa-table">
          <thead><tr><Th>Concepto</Th><Th right>Periodo 1</Th><Th right>Periodo 2</Th><Th right>Diferencia</Th><Th right>Variación</Th></tr></thead>
          <tbody>{rows.map(([l, f]) => { const v1 = f(a), v2 = f(b), dif = v1 - v2; return (
            <tr key={l}><Td className="font-medium">{l}</Td><Td right><Money v={v1} /></Td><Td right><Money v={v2} /></Td><Td right><Money v={dif} /></Td><Td right>{v2 ? pct((dif / Math.abs(v2)) * 100) : "—"}</Td></tr>); })}</tbody>
        </Table>
      )}
    </Card>
  );
}

function Otros({ p }) {
  const { user } = useAuth();
  const sens = user?.rol === "admin" || user?.ver_datos_sensibles;
  return (
    <div className="grid md:grid-cols-2 gap-4">
      <Card title="Facturas pendientes de cobro y antigüedad de saldos"><p className="text-[13px] text-slate-600 mb-3">Situación actual por factura y por cliente (1-30, 31-60, 61-90, más de 90 días). Consulta interactiva en el apartado Cobros.</p><ExportBtns tipo="cobros" {...p} /></Card>
      <Card title="Coste total de personal"><p className="text-[13px] text-slate-600 mb-3">Coste por trabajador, Seguridad Social, distribución entre destinos y no imputado para el periodo.</p>{sens ? <ExportBtns tipo="personal" {...p} /> : <StatusBadge s="consulta" />}</Card>
      <Card title="Gastos generales de CENTRAL"><p className="text-[13px] text-slate-600">Incluidos en el apartado E del informe general (personal de oficina, alquileres, suministros, administrativos y otros).</p></Card>
    </div>
  );
}

export default function Informes() {
  const hoy = todayISO();
  const [p, setP] = useState({ desde: `${hoy.slice(0, 4)}-01-01`, hasta: monthRange(hoy.slice(0, 7)).hasta });
  return (
    <div className="fade-in">
      <PageHeader title="Informes de gestión y rentabilidad" subtitle="Facturación sin IVA y gastos; los cobros indican la tesorería" />
      <Tabs defaultValue="general">
        <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
          <TabsList className="flex-wrap h-auto">
            {[["general", "General A–F"], ["trabajos", "Por trabajo"], ["lugares", "Por lugar"], ["clientes", "Por cliente"], ["servicios", "Por tipo de servicio"], ["mensual", "Mensual"], ["emitidas", "Facturas emitidas"], ["recibidas", "Facturas recibidas"], ["iva", "IVA"], ["comparativa", "Comparativa"], ["otros", "Cobros y personal"]].map(([v, l]) => (
              <TabsTrigger key={v} value={v} data-testid={`inf-tab-${v}`}>{l}</TabsTrigger>
            ))}
          </TabsList>
        </div>
        <div className="mb-4"><Periodo p={p} setP={setP} /></div>
        <TabsContent value="general"><General p={p} /></TabsContent>
        <TabsContent value="trabajos"><Rows tipo="trabajos" p={p} title="Resultado por presupuesto, obra o trabajo" testid="informe-trabajos" cols={[["Ref.", (r) => r.referencia], ["Cliente", (r) => r.cliente], ["Descripción", (r) => r.descripcion], ["Estado", (r) => <StatusBadge s={r.estado} />], ["Presupuestado", ...M("presupuestado")], ["Facturado", ...M("facturado")], ["Cobrado", ...M("cobrado")], ["Gastos directos", ...M("gastos")], ["Personal", ...M("personal")], res, margen]} /></TabsContent>
        <TabsContent value="lugares"><Rows tipo="lugares" p={p} title="Rentabilidad por lugar de trabajo" testid="informe-lugares" cols={[["Cliente", (r) => r.cliente], ["Lugar", (r) => r.lugar], ["Servicios contratados", (r) => <span className="text-[12px]">{r.servicios || "—"}</span>], ["Continuados", ...M("ingresos_continuados")], ["Puntuales", ...M("ingresos_puntuales")], ["Cobros", ...M("cobrado")], ["Gastos directos", ...M("gastos")], ["Personal", ...M("personal")], res, margen]} /></TabsContent>
        <TabsContent value="clientes"><Rows tipo="clientes" p={p} title="Rentabilidad por cliente" testid="informe-clientes" cols={[["Cliente", (r) => r.cliente], ["Facturado", ...M("facturado")], ["Cobrado", ...M("cobrado")], ["Gastos directos", ...M("gastos")], ["Personal", ...M("personal")], res, margen]} /></TabsContent>
        <TabsContent value="servicios"><Rows tipo="servicios" p={p} title="Facturación por tipo de servicio (categoría del catálogo)" testid="informe-servicios" cols={[["Tipo de servicio", (r) => r.categoria], ["Líneas", (r) => r.lineas, true], ["Facturado (base)", ...M("facturado")]]} /></TabsContent>
        <TabsContent value="mensual"><Mensual p={p} /></TabsContent>
        <TabsContent value="emitidas"><Rows tipo="emitidas" p={p} title="Libro de facturas emitidas" testid="informe-emitidas" cols={[["Número", (r) => <span className="font-mono text-[12px]">{r.numero}</span>], ["Fecha", (r) => fdate(r.fecha)], ["Cliente", (r) => r.cliente], ["NIF", (r) => r.nif], ["Tipo", (r) => <span className="text-[12px]">{r.tipo_factura}{r.rectifica ? ` rect. ${r.rectifica}` : ""} {r.estado === "anulada" && <StatusBadge s="anulada" />}</span>], ["Desglose IVA", (r) => <span className="text-[11px] text-slate-600">{r.desglose}</span>], ["Base", ...M("base")], ["Cuota IVA", ...M("cuota")], ["Total", ...M("total")]]} /></TabsContent>
        <TabsContent value="recibidas"><Rows tipo="recibidas" p={p} title="Libro de facturas recibidas (gastos y justificantes)" testid="informe-recibidas" cols={[["Fecha", (r) => fdate(r.fecha)], ["Nº factura", (r) => r.justificante || "—"], ["Proveedor", (r) => r.proveedor || "—"], ["NIF", (r) => r.nif || "—"], ["Concepto", (r) => r.concepto], ["IVA", (r) => <span className="text-[12px]">{r.tratamiento}{r.ambito === "central" ? " · CENTRAL" : ""}</span>], ["Base", ...M("base")], ["Cuota", ...M("cuota")], ["Deducible", ...M("iva_deducible")], ["No deducible", ...M("iva_no_deducible")], ["Total", ...M("total")]]} /></TabsContent>
        <TabsContent value="iva"><Iva p={p} /></TabsContent>
        <TabsContent value="comparativa"><Comparativa /></TabsContent>
        <TabsContent value="otros"><Otros p={p} /></TabsContent>
      </Tabs>
    </div>
  );
}
