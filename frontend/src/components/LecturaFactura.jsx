import { useState } from "react";
import { toast } from "sonner";
import { ScanLine, Loader2, AlertTriangle, CheckCircle2, Paperclip } from "lucide-react";
import { api, errMsg, eur, todayISO } from "@/lib/api";

const ORIGEN = {
  qr: "Leída en el ordenador desde el código QR VERI*FACTU",
  texto: "Leída en el ordenador desde el texto del PDF",
  ia: "Leída con inteligencia artificial (Internet)",
  "qr+ia": "QR VERI*FACTU + inteligencia artificial",
  ninguno: "No se ha podido leer automáticamente",
};

export function prefillDesdeLectura(r, base) {
  const d = r.datos || {};
  const des = (d.desglose || []).filter((x) => x.tipo_iva != null);
  const tipo = des.length ? Number(des[0].tipo_iva) : base.tipo_iva;
  const exenta = d.exenta && !des.some((x) => x.tipo_iva > 0);
  return {
    ...base,
    fecha: d.fecha || base.fecha || todayISO(),
    numero_justificante: d.numero_factura || "",
    proveedor_id: d.proveedor_id || "",
    proveedor_nombre: d.proveedor_id ? "" : d.proveedor_nombre || "",
    concepto: d.concepto || (d.numero_factura ? `Factura ${d.numero_factura}` : ""),
    total: d.total ?? "",
    tratamiento_iva: exenta ? "exento" : "sujeto",
    tipo_iva: [21, 10, 5, 4, 0].includes(tipo) ? tipo : 21,
    archivo_id: r.archivo_id,
  };
}

export function LeerFacturaButton({ onLeida }) {
  const [busy, setBusy] = useState(false);
  const leer = async (file) => {
    setBusy(true);
    const fd = new FormData(); fd.append("file", file);
    try { const r = await api.post("/gastos/leer-factura", fd, { timeout: 120000 }); onLeida(r.data); }
    catch (e) { toast.error(errMsg(e)); }
    finally { setBusy(false); }
  };
  return (
    <label className={`inline-flex h-[34px] items-center gap-2 rounded-md border border-[#1e3a5f] bg-white px-3 text-[13px] font-medium text-[#1e3a5f] ${busy ? "opacity-60" : "cursor-pointer hover:bg-slate-50"}`} data-testid="leer-factura-button">
      {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <ScanLine className="h-4 w-4" />} {busy ? "Leyendo factura…" : "Leer factura"}
      <input data-testid="leer-factura-input" type="file" accept="application/pdf,image/jpeg,image/png,image/webp" className="hidden" disabled={busy}
        onChange={(e) => { const f = e.target.files[0]; e.target.value = ""; if (f) leer(f); }} />
    </label>
  );
}

export function LecturaPanel({ lectura, altaProv, setAltaProv, dividir, setDividir }) {
  const d = lectura.datos || {};
  const des = (d.desglose || []).filter((x) => x.base != null);
  const ok = lectura.origen !== "ninguno";
  const verArchivo = async () => { const r = await api.get(`/archivos/${lectura.archivo_id}`, { responseType: "blob" }); window.open(URL.createObjectURL(r.data), "_blank"); };
  return (
    <div className="mb-3 space-y-2 rounded-md border border-sky-200 bg-sky-50 p-3 text-[12.5px]" data-testid="lectura-panel">
      <div className="flex flex-wrap items-center gap-2">
        {ok ? <CheckCircle2 className="h-4 w-4 text-emerald-700" /> : <AlertTriangle className="h-4 w-4 text-amber-700" />}
        <span className="font-medium" data-testid="lectura-origen">{ORIGEN[lectura.origen] || lectura.origen}</span>
        <button type="button" onClick={verArchivo} className="ml-auto inline-flex items-center gap-1 text-[#1e3a5f] underline" data-testid="lectura-ver-archivo"><Paperclip className="h-3.5 w-3.5" /> {lectura.nombre}</button>
      </div>
      <div className="text-slate-600">Revise los datos antes de guardar. El archivo quedará adjunto como justificante.</div>
      {(lectura.avisos || []).map((a, i) => <div key={i} className="flex gap-1.5 text-amber-900" data-testid={`lectura-aviso-${i}`}><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {a}</div>)}
      {!d.proveedor_id && d.proveedor_nombre && (
        <label className="flex items-center gap-2" data-testid="lectura-alta-proveedor">
          <input type="checkbox" checked={altaProv} onChange={(e) => setAltaProv(e.target.checked)} />
          Dar de alta el proveedor «{d.proveedor_nombre}»{d.proveedor_nif ? ` (${d.proveedor_nif})` : ""}
        </label>
      )}
      {d.proveedor_id && <div className="text-emerald-800">Proveedor reconocido por su NIF: {d.proveedor_nombre_registrado}</div>}
      {des.length > 1 && (
        <div className="rounded border border-sky-200 bg-white p-2" data-testid="lectura-desglose">
          {des.map((x, i) => <div key={i} className="flex justify-between"><span>IVA {x.tipo_iva}%: base {eur(x.base)}</span><span>cuota {eur(x.cuota)} · total {eur((x.base || 0) + (x.cuota || 0))}</span></div>)}
          <label className="mt-1 flex items-center gap-2 font-medium"><input type="checkbox" data-testid="lectura-dividir" checked={dividir} onChange={(e) => setDividir(e.target.checked)} /> Registrar un gasto por cada tipo de IVA</label>
          {dividir && <div className="mt-1 text-[11.5px] text-amber-900" data-testid="lectura-dividir-nota">Se guardarán los importes de este desglose (uno por tipo). El total y el tipo de IVA del formulario no se usarán; desmarque la casilla si prefiere un único gasto.</div>}
        </div>
      )}
    </div>
  );
}
