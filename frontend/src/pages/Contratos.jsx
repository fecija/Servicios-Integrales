import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { FilePlus2 } from "lucide-react";
import CrudPage from "@/components/CrudPage";
import { Button } from "@/components/ui/button";
import { api, errMsg, TRATAMIENTOS, CAUSAS_EXENCION, fdate } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Card, StatusBadge, Money, Table, Th, Td, Empty, useList } from "@/components/common";

const PER = ["mensual", "bimestral", "trimestral", "semestral", "anual"].map((p) => ({ v: p, l: p[0].toUpperCase() + p.slice(1) }));

function Propuestas() {
  const [items, reload] = useList("/contratos-propuestas");
  const { canWrite } = useAuth();
  const nav = useNavigate();
  const gen = async (p) => {
    try { const r = await api.post(`/contratos/${p.contrato_id}/generar-borrador`, { periodo: p.periodo }); toast.success("Borrador generado: revíselo antes de emitir"); nav(`/facturas/${r.data.id}`); }
    catch (e) { toast.error(errMsg(e)); reload(); }
  };
  return (
    <Card title="Propuestas de facturación periódica pendientes" className="mb-4" testid="propuestas-card">
      {items && items.length === 0 ? <Empty text="No hay periodos pendientes de facturar" /> : (
        <Table testid="propuestas-table">
          <thead><tr><Th>Contrato</Th><Th>Cliente</Th><Th>Concepto</Th><Th>Periodo</Th><Th right>Importe base</Th><Th /></tr></thead>
          <tbody>{(items || []).map((p) => (
            <tr key={p.contrato_id + p.periodo} data-testid={`propuesta-${p.referencia}-${p.periodo}`}>
              <Td className="font-medium">{p.referencia}</Td><Td>{p.cliente_nombre}</Td><Td>{p.concepto}</Td><Td>{p.periodo.slice(5)}/{p.periodo.slice(0, 4)} · {p.periodicidad}</Td>
              <Td right><Money v={p.precio} /></Td>
              <Td right>{canWrite && <Button size="sm" variant="outline" data-testid={`propuesta-generar-${p.referencia}-${p.periodo}`} onClick={() => gen(p)}><FilePlus2 /> Generar borrador</Button>}</Td>
            </tr>))}</tbody>
        </Table>
      )}
      <p className="text-[11px] text-slate-500 mt-2">Las facturas periódicas nunca se emiten automáticamente: se genera un borrador que debe revisar y emitir.</p>
    </Card>
  );
}

export default function ContratosPage() {
  const [clientes] = useList("/m/clientes");
  const [lugares] = useList("/m/lugares");
  const [catalogo] = useList("/m/catalogo");
  const [show, setShow] = useState(true);
  const cliName = Object.fromEntries((clientes || []).map((c) => [c.id, c.nombre]));
  return (
    <div>
      {show && <Propuestas />}
      <CrudPage
        title="Contratos recurrentes" subtitle="Servicios continuados: conserjería, jardinería, limpieza, mantenimiento…" endpoint="/contratos" testid="contratos"
        headerExtra={<Button variant="outline" className="h-[34px]" onClick={() => setShow(!show)}>{show ? "Ocultar" : "Ver"} propuestas</Button>}
        defaults={{ periodicidad: "mensual", tipo_iva: 21, tratamiento_iva: "sujeto", estado: "activo" }}
        toPayload={(f) => ({ ...f, precio: Number(f.precio || 0), tipo_iva: Number(f.tipo_iva || 0), dias_vencimiento: f.dias_vencimiento === "" ? null : f.dias_vencimiento })}
        fields={[
          { k: "cliente_id", l: "Cliente", type: "select", required: true, options: (clientes || []).map((c) => ({ v: c.id, l: c.nombre })), span: 2 },
          { k: "lugar_id", l: "Lugar de prestación (del mismo cliente)", type: "select", span: 2, options: (lugares || []).map((l) => ({ v: l.id, l: `${l.nombre} — ${cliName[l.cliente_id] || ""}` })) },
          { k: "servicio_id", l: "Servicio del catálogo", type: "select", span: 2, options: (catalogo || []).map((c) => ({ v: c.id, l: c.descripcion })) },
          { k: "concepto", l: "Concepto a facturar", required: true, span: 2 },
          { k: "precio", l: "Precio por periodo (sin IVA)", type: "number", required: true },
          { k: "periodicidad", l: "Periodicidad", type: "select", options: PER, placeholder: undefined },
          { k: "tratamiento_iva", l: "Tratamiento IVA", type: "select", options: TRATAMIENTOS, placeholder: undefined },
          { k: "tipo_iva", l: "Tipo IVA %", type: "number", hidden: (f) => f.tratamiento_iva !== "sujeto" },
          { k: "causa_exencion", l: "Causa exención", type: "select", options: CAUSAS_EXENCION.map((c) => ({ v: c, l: c })), hidden: (f) => f.tratamiento_iva !== "exento" },
          { k: "fecha_inicio", l: "Fecha de inicio", type: "date", required: true }, { k: "fecha_fin", l: "Fecha de finalización", type: "date" },
          { k: "dias_vencimiento", l: "Días de vencimiento", type: "number" },
          { k: "estado", l: "Estado", type: "select", options: [{ v: "activo", l: "Activo" }, { v: "suspendido", l: "Suspendido" }, { v: "finalizado", l: "Finalizado" }], placeholder: undefined },
          { k: "condiciones", l: "Condiciones particulares", type: "textarea" },
        ]}
        columns={[
          { l: "Referencia", render: (c) => <span className="font-medium">{c.referencia}</span> }, { k: "cliente_nombre", l: "Cliente" }, { k: "concepto", l: "Concepto" },
          { k: "periodicidad", l: "Periodicidad" }, { l: "Inicio", render: (c) => fdate(c.fecha_inicio) }, { l: "Precio", right: true, render: (c) => <Money v={c.precio} /> },
          { l: "Estado", render: (c) => <StatusBadge s={c.estado === "finalizado" ? "finalizado_c" : c.estado} /> },
        ]}
      />
    </div>
  );
}
