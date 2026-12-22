import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { fdate, todayISO, monthRange } from "@/lib/api";
import { PageHeader, Card, StatusBadge, Money, Empty, Table, Th, Td, TextInput, useList } from "@/components/common";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";

const TRAMOS = [["no_vencido", "No vencido"], ["d1_30", "1–30 días"], ["d31_60", "31–60 días"], ["d61_90", "61–90 días"], ["d90", "Más de 90 días"]];

function Saldos() {
  const [s] = useList("/cobros/saldos");
  const nav = useNavigate();
  if (!s) return null;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-6 gap-3" data-testid="antiguedad-tramos">
        {TRAMOS.map(([k, l]) => (
          <div key={k} className={`rounded-md border bg-white p-3 ${k === "d90" && s.tramos[k] > 0 ? "border-red-300" : "border-slate-300/80"}`}>
            <div className="text-[11px] text-slate-500">{l}</div><div className="mt-1 text-[17px] font-semibold" data-testid={`tramo-${k}`}><Money v={s.tramos[k]} /></div>
          </div>
        ))}
        <div className="rounded-md border border-[#1e3a5f] bg-[#e0ecfb] p-3"><div className="text-[11px] text-[#0c2340]">Total pendiente</div><div className="mt-1 text-[17px] font-semibold text-[#0c2340]" data-testid="saldo-total"><Money v={s.total} /></div></div>
      </div>
      <Card title="Facturas pendientes, parciales y vencidas">
        {s.facturas.length === 0 ? <Empty text="No hay facturas pendientes de cobro" /> : (
          <Table testid="pendientes-table">
            <thead><tr><Th>Factura</Th><Th>Cliente</Th><Th>Emisión</Th><Th>Vencimiento</Th><Th>Estado</Th><Th right>Días vencida</Th><Th right>Total</Th><Th right>Cobrado</Th><Th right>Pendiente</Th></tr></thead>
            <tbody>{s.facturas.map((f) => (
              <tr key={f.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/facturas/${f.id}`)}>
                <Td className="font-medium text-[#1e3a5f]">{f.numero}</Td><Td>{f.cliente_snapshot.nombre}</Td><Td>{fdate(f.fecha)}</Td><Td>{fdate(f.vencimiento)}</Td>
                <Td><StatusBadge s={f.estado_cobro} /></Td><Td right>{f.dias_vencida || "—"}</Td><Td right><Money v={f.total} /></Td><Td right><Money v={f.cobrado} /></Td><Td right className="font-semibold"><Money v={f.pendiente} /></Td>
              </tr>))}</tbody>
          </Table>
        )}
      </Card>
      <Card title="Saldos pendientes por cliente y antigüedad">
        {s.por_cliente.length === 0 ? <Empty /> : (
          <Table testid="saldos-cliente-table">
            <thead><tr><Th>Cliente</Th><Th right>Facturas</Th>{TRAMOS.map(([k, l]) => <Th key={k} right>{l}</Th>)}<Th right>Total</Th></tr></thead>
            <tbody>{s.por_cliente.map((c) => (
              <tr key={c.cliente_id}><Td className="font-medium">{c.cliente_nombre}</Td><Td right>{c.facturas}</Td>{TRAMOS.map(([k]) => <Td key={k} right><Money v={c[k]} /></Td>)}<Td right className="font-semibold"><Money v={c.pendiente} /></Td></tr>
            ))}</tbody>
          </Table>
        )}
      </Card>
      {s.saldos_a_favor.length > 0 && (
        <Card title="Saldos a favor de clientes (cobros en exceso)">
          {s.saldos_a_favor.map((x) => <div key={x.cliente_nombre} className="flex justify-between text-[13px] py-1"><span>{x.cliente_nombre}</span><Money v={x.importe} /></div>)}
        </Card>
      )}
    </div>
  );
}

function CobrosPeriodo() {
  const [mes, setMes] = useState(todayISO().slice(0, 7));
  const { desde, hasta } = monthRange(mes);
  const [items] = useList(`/cobros?desde=${desde}&hasta=${hasta}`);
  const total = (items || []).reduce((s, c) => s + c.importe, 0);
  const porCliente = Object.values((items || []).reduce((acc, c) => {
    acc[c.cliente_id] = acc[c.cliente_id] || { n: c.cliente_nombre, s: 0 };
    acc[c.cliente_id].s += c.importe;
    return acc;
  }, {}));
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <TextInput type="month" data-testid="cobros-mes" value={mes} onChange={(e) => setMes(e.target.value)} className="w-40" />
        <span className="text-[13px] text-slate-600">Total cobrado en el periodo: <Money v={total} className="font-semibold" testid="cobros-periodo-total" /></span>
      </div>
      <div className="grid lg:grid-cols-[1fr_320px] gap-4">
        <Card title="Cobros realizados">
          {items && items.length === 0 ? <Empty text="Sin cobros en el periodo" /> : (
            <Table testid="cobros-table">
              <thead><tr><Th>Fecha</Th><Th>Factura</Th><Th>Cliente</Th><Th>Forma</Th><Th>Referencia</Th><Th right>Importe</Th></tr></thead>
              <tbody>{(items || []).map((c) => <tr key={c.id}><Td>{fdate(c.fecha)}</Td><Td className="font-medium">{c.factura_numero}</Td><Td>{c.cliente_nombre}</Td><Td>{c.forma}</Td><Td>{c.referencia}</Td><Td right><Money v={c.importe} /></Td></tr>)}</tbody>
            </Table>
          )}
        </Card>
        <Card title="Cobros por cliente">
          {porCliente.map((c) => <div key={c.n} className="flex justify-between text-[13px] py-1 border-b border-slate-100"><span>{c.n}</span><Money v={c.s} /></div>)}
        </Card>
      </div>
    </div>
  );
}

export default function CobrosPage() {
  return (
    <div className="fade-in">
      <PageHeader title="Cobros" subtitle="Control de cobro de facturas emitidas. Registre los cobros desde la ficha de cada factura." />
      <Tabs defaultValue="pendientes">
        <TabsList><TabsTrigger value="pendientes" data-testid="tab-pendientes">Pendientes y antigüedad</TabsTrigger><TabsTrigger value="periodo" data-testid="tab-periodo">Cobros del periodo</TabsTrigger></TabsList>
        <TabsContent value="pendientes" className="mt-4"><Saldos /></TabsContent>
        <TabsContent value="periodo" className="mt-4"><CobrosPeriodo /></TabsContent>
      </Tabs>
    </div>
  );
}
