import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from "recharts";
import { todayISO, monthRange, eur, fdate } from "@/lib/api";
import { PageHeader, Card, StatusBadge, Money, Empty, Table, Th, Td, TextInput, useList } from "@/components/common";

function Kpi({ label, value, hint, tone, testid }) {
  return (
    <div className="rounded-md border border-slate-300/80 bg-white p-4">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div className={`mt-1 text-[24px] font-semibold tabular-nums leading-tight ${tone || "text-slate-900"}`} data-testid={testid}><Money v={value} /></div>
      {hint && <div className="mt-1 text-[11px] text-slate-400">{hint}</div>}
    </div>
  );
}

export default function Dashboard() {
  const [mes, setMes] = useState(todayISO().slice(0, 7));
  const { desde, hasta } = monthRange(mes);
  const [d] = useList(`/dashboard?desde=${desde}&hasta=${hasta}`);
  const [evo] = useList("/dashboard/evolucion");
  const nav = useNavigate();
  return (
    <div className="fade-in space-y-4">
      <PageHeader title="Panel principal" subtitle="Situación económica del periodo seleccionado">
        <TextInput type="month" data-testid="dashboard-mes" value={mes} onChange={(e) => setMes(e.target.value)} className="w-40" />
      </PageHeader>
      {d && (
        <>
          <div className="grid gap-3 grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            <Kpi label="Facturación del periodo (base)" value={d.facturado} hint={`Con IVA: ${eur(d.facturado_total)}`} testid="kpi-facturado" />
            <Kpi label="Cobros recibidos" value={d.cobros} tone="text-emerald-700" testid="kpi-cobros" />
            <Kpi label="Facturas pendientes de cobro" value={d.pendiente_cobro} hint={`Vencido: ${eur(d.vencido)}`} tone={d.vencido > 0 ? "text-red-700" : undefined} testid="kpi-pendiente" />
            <Kpi label="Gastos de explotación" value={d.gastos_explotacion} hint={`Pendientes de pago: ${eur(d.gastos_pendientes_pago)}`} testid="kpi-gastos" />
            <Kpi label="Costes de personal" value={d.personal} hint={`CENTRAL (en gastos generales): ${eur(d.personal_central)}`} testid="kpi-personal" />
            <Kpi label="Resultado estimado" value={d.resultado} hint={`Explotación ${eur(d.resultado_explotacion)} · CENTRAL ${eur(d.gastos_central)}`} tone={d.resultado >= 0 ? "text-emerald-700" : "text-red-700"} testid="kpi-resultado" />
          </div>
          <div className="flex flex-wrap gap-2 text-[12px]">
            <span className="rounded-full bg-white border border-slate-300 px-3 py-1">{d.borradores} borradores de factura</span>
            <span className="rounded-full bg-white border border-slate-300 px-3 py-1">{d.presupuestos_abiertos} presupuestos abiertos</span>
            <span className="rounded-full bg-white border border-slate-300 px-3 py-1">{d.trabajos_en_curso} trabajos en curso</span>
          </div>
          <div className="grid lg:grid-cols-[1.4fr_1fr] gap-4">
            <Card title="Evolución últimos 12 meses">
              <div className="h-[260px]" data-testid="evolucion-chart">
                <ResponsiveContainer>
                  <BarChart data={evo || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="mes" tickFormatter={(m) => m.slice(5) + "/" + m.slice(2, 4)} fontSize={11} />
                    <YAxis fontSize={11} tickFormatter={(v) => `${Math.round(v / 1000)}k`} />
                    <Tooltip formatter={(v) => eur(v)} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="facturado" name="Facturado" fill="#1e3a5f" radius={[2, 2, 0, 0]} />
                    <Bar dataKey="cobros" name="Cobrado" fill="#0d9488" radius={[2, 2, 0, 0]} />
                    <Bar dataKey="gastos" name="Gastos" fill="#d97706" radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card title="Últimas facturas emitidas">
              {d.recientes.length === 0 ? <Empty text="Todavía no hay facturas emitidas" /> : (
                <Table>
                  <tbody>{d.recientes.map((f) => (
                    <tr key={f.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/facturas/${f.id}`)}>
                      <Td className="font-medium text-[#1e3a5f]">{f.numero}</Td><Td>{fdate(f.fecha)}</Td><Td>{f.cliente_snapshot?.nombre}</Td><Td><StatusBadge s={f.estado} /></Td><Td right><Money v={f.total} /></Td>
                    </tr>))}</tbody>
                </Table>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
