import { useParams, useNavigate } from "react-router-dom";
import { fdate, TIPO_CLIENTE } from "@/lib/api";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { PageHeader, Card, KV, StatusBadge, Money, Empty, Table, Th, Td, useList } from "@/components/common";

const tipoLbl = Object.fromEntries(TIPO_CLIENTE.map((t) => [t.v, t.l]));

function Rows({ items, cols, link, testid }) {
  const nav = useNavigate();
  if (!items) return null;
  if (!items.length) return <Empty />;
  return (
    <Table testid={testid}>
      <thead><tr>{cols.map((c) => <Th key={c[0]} right={c[2]}>{c[0]}</Th>)}</tr></thead>
      <tbody>{items.map((it) => (
        <tr key={it.id} className={link ? "cursor-pointer hover:bg-slate-50" : ""} onClick={() => link && nav(link(it))}>
          {cols.map((c) => <Td key={c[0]} right={c[2]}>{c[1](it)}</Td>)}
        </tr>))}</tbody>
    </Table>
  );
}

export default function ClienteDetalle() {
  const { id } = useParams();
  const [c] = useList(`/m/clientes/${id}`);
  const [lugares] = useList(`/m/lugares?cliente_id=${id}`);
  const [pres] = useList(`/presupuestos?cliente_id=${id}`);
  const [trab] = useList(`/trabajos?cliente_id=${id}`);
  const [cont] = useList(`/contratos?cliente_id=${id}`);
  const [facts] = useList(`/facturas?cliente_id=${id}`);
  if (!c) return null;
  const pendiente = (facts || []).reduce((s, f) => s + (f.pendiente || 0), 0);
  const facturado = (facts || []).filter((f) => f.estado === "emitida").reduce((s, f) => s + f.base_imponible, 0);
  return (
    <div className="fade-in space-y-4">
      <PageHeader title={c.nombre} subtitle={`${tipoLbl[c.tipo] || ""} · ${c.nif || "sin NIF"}`} />
      <div className="grid lg:grid-cols-[340px_1fr] gap-4">
        <div className="space-y-4">
          <Card title="Datos fiscales y de contacto">
            <KV k="CIF/NIF" v={c.nif || "—"} /><KV k="Domicilio" v={c.direccion || "—"} /><KV k="Población" v={[c.cp, c.poblacion, c.provincia].filter(Boolean).join(" ") || "—"} />
            <KV k="Teléfono" v={c.telefono || "—"} /><KV k="Correo" v={c.email || "—"} />
            {c.observaciones && <p className="mt-2 text-[12px] text-slate-500">{c.observaciones}</p>}
          </Card>
          <Card title="Contactos">
            {(c.contactos || []).length === 0 ? <Empty text="Sin contactos" /> : c.contactos.map((k, i) => (
              <div key={i} className="py-1.5 text-[13px] border-b border-slate-100 last:border-0"><b>{k.nombre}</b> {k.cargo && <span className="text-slate-500">· {k.cargo}</span>}<div className="text-[12px] text-slate-500">{[k.telefono, k.email].filter(Boolean).join(" · ")}</div></div>
            ))}
          </Card>
          <Card title="Resumen económico">
            <KV k="Facturado (base)" v={<Money v={facturado} />} testid="cliente-facturado" /><KV k="Pendiente de cobro" v={<Money v={pendiente} />} testid="cliente-pendiente" />
          </Card>
        </div>
        <Card>
          <Tabs defaultValue="lugares" className="p-3">
            <TabsList>
              <TabsTrigger value="lugares" data-testid="cliente-tab-lugares">Lugares ({lugares?.length ?? 0})</TabsTrigger>
              <TabsTrigger value="presupuestos" data-testid="cliente-tab-presupuestos">Presupuestos ({pres?.length ?? 0})</TabsTrigger>
              <TabsTrigger value="trabajos" data-testid="cliente-tab-trabajos">Trabajos ({trab?.length ?? 0})</TabsTrigger>
              <TabsTrigger value="contratos" data-testid="cliente-tab-contratos">Contratos ({cont?.length ?? 0})</TabsTrigger>
              <TabsTrigger value="facturas" data-testid="cliente-tab-facturas">Facturas ({facts?.length ?? 0})</TabsTrigger>
            </TabsList>
            <TabsContent value="lugares"><Rows items={lugares} cols={[["Lugar", (l) => l.nombre], ["Dirección", (l) => l.direccion], ["Población", (l) => l.poblacion]]} /></TabsContent>
            <TabsContent value="presupuestos"><Rows items={pres} link={(p) => `/presupuestos/${p.id}`} cols={[["Número", (p) => p.numero], ["Fecha", (p) => fdate(p.fecha)], ["Título", (p) => p.titulo], ["Estado", (p) => <StatusBadge s={p.estado} />], ["Total", (p) => <Money v={p.total} />, true]]} /></TabsContent>
            <TabsContent value="trabajos"><Rows items={trab} link={(t) => `/trabajos/${t.id}`} cols={[["Ref.", (t) => t.referencia], ["Título", (t) => t.titulo], ["Estado", (t) => <StatusBadge s={t.estado} />], ["Facturado", (t) => <Money v={t.economia.facturado} />, true], ["Resultado", (t) => <Money v={t.economia.resultado} />, true]]} /></TabsContent>
            <TabsContent value="contratos"><Rows items={cont} cols={[["Ref.", (x) => x.referencia], ["Concepto", (x) => x.concepto], ["Periodicidad", (x) => x.periodicidad], ["Precio", (x) => <Money v={x.precio} />, true]]} /></TabsContent>
            <TabsContent value="facturas"><Rows items={facts} testid="cliente-facturas-table" link={(f) => `/facturas/${f.id}`} cols={[["Número", (f) => f.numero || "Borrador"], ["Fecha", (f) => fdate(f.fecha)], ["Estado", (f) => <StatusBadge s={f.estado} />], ["Cobro", (f) => <StatusBadge s={f.estado_cobro} />], ["Total", (f) => <Money v={f.total} />, true], ["Pendiente", (f) => <Money v={f.pendiente} />, true]]} /></TabsContent>
          </Tabs>
        </Card>
      </div>
    </div>
  );
}
