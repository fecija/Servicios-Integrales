import { Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { NativeSelect, Money, Th, Td, Table } from "@/components/common";
import { calcLineas, TRATAMIENTOS, CAUSAS_EXENCION, UNIDADES } from "@/lib/api";

const TRAT_TXT = { exento: "Exento", isp: "ISP", no_sujeto: "No sujeto" };
const cell = "h-[30px] w-full rounded border border-slate-200 bg-white px-1.5 text-[13px] focus:outline-none focus:ring-2 focus:ring-[#1e3a5f]/30";

export function Totals({ desglose, base, cuota, total }) {
  return (
    <div className="flex flex-wrap justify-between gap-6 border-t border-slate-200 pt-3 mt-3" data-testid="totals-block">
      <table className="text-[12px]">
        <thead><tr className="text-slate-500"><th className="pr-6 text-left font-medium">Base</th><th className="pr-6 text-left font-medium">IVA</th><th className="text-left font-medium">Cuota</th></tr></thead>
        <tbody>
          {desglose.map((d, i) => (
            <tr key={i}>
              <td className="pr-6 tabular-nums"><Money v={d.base} /></td>
              <td className="pr-6">{d.tratamiento_iva === "sujeto" ? `${d.tipo_iva}%` : `${TRAT_TXT[d.tratamiento_iva]}${d.causa_exencion ? ` (${d.causa_exencion.slice(0, 2)})` : ""}`}</td>
              <td className="tabular-nums"><Money v={d.cuota} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="min-w-[240px] text-[13px]">
        <div className="flex justify-between py-0.5"><span className="text-slate-500">Base imponible</span><Money v={base} testid="total-base" /></div>
        <div className="flex justify-between py-0.5"><span className="text-slate-500">Cuota IVA</span><Money v={cuota} testid="total-cuota" /></div>
        <div className="flex justify-between border-t-2 border-[#1e3a5f] mt-1 pt-1 text-[16px] font-semibold text-[#1e3a5f]"><span>Total</span><Money v={total} testid="total-total" /></div>
      </div>
    </div>
  );
}

export default function LineEditor({ lineas, onChange, catalogo = [], tiposIva = [21, 10, 4, 0], readOnly }) {
  const calc = calcLineas(lineas);
  const upd = (i, patch) => onChange(lineas.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const fromCat = (i, id) => {
    const s = catalogo.find((c) => c.id === id);
    if (!s) return;
    upd(i, { servicio_id: s.id, codigo: s.codigo, descripcion: s.descripcion, unidad: s.unidad, precio: s.precio, tipo_iva: s.tipo_iva ?? 21,
      tratamiento_iva: s.tratamiento_iva || "sujeto", causa_exencion: s.causa_exencion || "" });
  };
  const add = () => onChange([...lineas, { descripcion: "", cantidad: 1, precio: 0, descuento: 0, tipo_iva: tiposIva[0], tratamiento_iva: "sujeto", unidad: "unidad" }]);
  return (
    <div data-testid="line-editor">
      <Table>
        <thead>
          <tr>
            {!readOnly && <Th className="w-44">Catálogo</Th>}
            <Th>Descripción</Th><Th className="w-20">Unidad</Th><Th right className="w-20">Cant.</Th><Th right className="w-24">Precio</Th>
            <Th right className="w-16">Dto %</Th><Th className="w-40">IVA</Th><Th right className="w-28">Importe</Th>{!readOnly && <Th className="w-10" />}
          </tr>
        </thead>
        <tbody>
          {calc.lineas.map((l, i) => (
            <tr key={i} data-testid={`line-row-${i}`}>
              {!readOnly && (
                <Td>
                  <select data-testid={`line-${i}-catalogo`} className={cell} value={l.servicio_id || ""} onChange={(e) => fromCat(i, e.target.value)}>
                    <option value="">Línea libre</option>
                    {catalogo.filter((c) => c.activo !== false).map((c) => <option key={c.id} value={c.id}>{c.codigo ? `${c.codigo} · ` : ""}{c.descripcion}</option>)}
                  </select>
                </Td>
              )}
              <Td>{readOnly ? l.descripcion : <textarea data-testid={`line-${i}-descripcion`} rows={1} className={`${cell} h-auto min-h-[30px] py-1`} value={l.descripcion || ""} onChange={(e) => upd(i, { descripcion: e.target.value })} />}</Td>
              <Td>{readOnly ? l.unidad : <select className={cell} value={l.unidad || ""} onChange={(e) => upd(i, { unidad: e.target.value })}><option value="">—</option>{UNIDADES.map((u) => <option key={u}>{u}</option>)}</select>}</Td>
              <Td right>{readOnly ? l.cantidad : <input data-testid={`line-${i}-cantidad`} type="number" step="0.01" className={`${cell} text-right`} value={l.cantidad} onChange={(e) => upd(i, { cantidad: e.target.value })} />}</Td>
              <Td right>{readOnly ? <Money v={l.precio} /> : <input data-testid={`line-${i}-precio`} type="number" step="0.01" className={`${cell} text-right`} value={l.precio} onChange={(e) => upd(i, { precio: e.target.value })} />}</Td>
              <Td right>{readOnly ? (l.descuento || "") : <input data-testid={`line-${i}-descuento`} type="number" step="0.01" className={`${cell} text-right`} value={l.descuento} onChange={(e) => upd(i, { descuento: e.target.value })} />}</Td>
              <Td>
                {readOnly ? (l.tratamiento_iva === "sujeto" ? `${l.tipo_iva}%` : TRAT_TXT[l.tratamiento_iva]) : (
                  <div className="space-y-1">
                    <select data-testid={`line-${i}-tratamiento`} className={cell} value={l.tratamiento_iva} onChange={(e) => upd(i, { tratamiento_iva: e.target.value })}>
                      {TRATAMIENTOS.map((t) => <option key={t.v} value={t.v}>{t.l}</option>)}
                    </select>
                    {l.tratamiento_iva === "sujeto" && (
                      <select data-testid={`line-${i}-tipo-iva`} className={cell} value={l.tipo_iva} onChange={(e) => upd(i, { tipo_iva: Number(e.target.value) })}>
                        {tiposIva.map((t) => <option key={t} value={t}>{t}%</option>)}
                      </select>
                    )}
                    {l.tratamiento_iva === "exento" && (
                      <NativeSelect testid={`line-${i}-causa`} value={l.causa_exencion} onChange={(v) => upd(i, { causa_exencion: v })} options={CAUSAS_EXENCION.map((c) => ({ v: c, l: c }))} placeholder="Causa…" className="h-[30px]" />
                    )}
                  </div>
                )}
              </Td>
              <Td right className="font-medium"><Money v={l.importe} /></Td>
              {!readOnly && <Td><button data-testid={`line-${i}-remove`} onClick={() => onChange(lineas.filter((_, j) => j !== i))} className="p-1 text-slate-400 hover:text-red-700"><Trash2 className="h-4 w-4" /></button></Td>}
            </tr>
          ))}
        </tbody>
      </Table>
      {!readOnly && <Button data-testid="add-line-button" variant="outline" size="sm" className="mt-2" onClick={add}><Plus /> Añadir línea</Button>}
      <Totals desglose={calc.desglose} base={calc.base} cuota={calc.cuota} total={calc.total} />
    </div>
  );
}
