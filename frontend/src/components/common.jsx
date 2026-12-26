import { useEffect, useRef, useState } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { api, eur } from "@/lib/api";

export const PageHeader = ({ title, subtitle, children }) => (
  <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
    <div>
      <h1 className="text-[22px] font-semibold tracking-tight text-slate-900" data-testid="page-title">{title}</h1>
      {subtitle && <p className="text-[13px] text-slate-500 mt-0.5">{subtitle}</p>}
    </div>
    <div className="flex flex-wrap items-center gap-2">{children}</div>
  </div>
);

const TONES = {
  neutral: "bg-slate-100 text-slate-700",
  info: "bg-blue-50 text-blue-800",
  success: "bg-emerald-50 text-emerald-800",
  warning: "bg-amber-50 text-amber-800",
  error: "bg-red-50 text-red-800",
  outline: "border border-slate-300 text-slate-500",
};
const STATUS = {
  en_preparacion: ["En preparación", "neutral"], presentado: ["Presentado", "info"], aprobado: ["Aprobado", "success"],
  rechazado: ["Rechazado", "error"], anulado: ["Anulado", "outline"], borrador: ["Borrador", "neutral"], emitida: ["Emitida", "success"],
  anulada: ["Anulada", "error"], cobrada: ["Cobrada", "success"], parcial: ["Parcial", "warning"], pendiente: ["Pendiente", "info"],
  vencida: ["Vencida", "error"], abono: ["Abono", "outline"], planificado: ["Planificado", "neutral"], en_curso: ["En curso", "info"],
  finalizado: ["Finalizado", "success"], facturado: ["Facturado", "neutral"], cerrado: ["Cerrado", "outline"], activo: ["Activo", "success"], suspendido: ["Suspendido", "warning"],
  finalizado_c: ["Finalizado", "outline"], pagado: ["Pagado", "success"], admin: ["Administrador", "info"], editor: ["Introducción de datos", "neutral"],
  consulta: ["Consulta", "outline"], rectificada: ["Rectificada", "warning"],
  explotacion: ["Explotación", "info"], central: ["CENTRAL", "warning"], exclusiva: ["Exclusiva", "success"], compartida: ["Compartida", "info"],
  sin_imputar: ["Sin imputar", "neutral"], abierto: ["Abierto", "info"], inactivo: ["Inactivo", "outline"], integra: ["Íntegra", "success"], danada: ["Dañada", "error"],
};

export const StatusBadge = ({ s, testid }) => {
  const [label, tone] = STATUS[s] || [s, "neutral"];
  if (!s || s === "-") return <span className="text-slate-400">—</span>;
  return (
    <span data-testid={testid} className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium whitespace-nowrap ${TONES[tone]}`}>
      {label}
    </span>
  );
};

export const Field = ({ label, children, className = "" }) => (
  <div className={`space-y-1 ${className}`}>
    <Label className="text-[11px] font-medium text-slate-500">{label}</Label>
    {children}
  </div>
);

export const NativeSelect = ({ value, onChange, options, placeholder, testid, disabled, className = "" }) => (
  <select
    data-testid={testid}
    disabled={disabled}
    value={value ?? ""}
    onChange={(e) => onChange(e.target.value)}
    className={`h-[34px] w-full rounded-md border border-slate-300 bg-white px-2 text-[13px] focus:outline-none focus:ring-2 focus:ring-[#1e3a5f]/30 disabled:bg-slate-50 ${className}`}
  >
    {placeholder !== undefined && <option value="">{placeholder}</option>}
    {options.map((o) => (
      <option key={o.v} value={o.v}>{o.l}</option>
    ))}
  </select>
);

export const Money = ({ v, className = "", testid }) => (
  <span data-testid={testid} className={`tabular-nums whitespace-nowrap ${Number(v) < 0 ? "text-red-700" : ""} ${className}`}>{eur(v)}</span>
);

export const Card = ({ children, className = "", title, action, testid }) => (
  <section data-testid={testid} className={`rounded-md border border-slate-300/80 bg-white ${className}`}>
    {title && (
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5">
        <h2 className="text-[13px] font-semibold text-slate-800">{title}</h2>
        {action}
      </div>
    )}
    <div className={title ? "p-4" : ""}>{children}</div>
  </section>
);

export const Empty = ({ text = "No hay registros" }) => (
  <div className="py-10 text-center text-[13px] text-slate-400" data-testid="empty-state">{text}</div>
);

export const KV = ({ k, v, testid }) => (
  <div className="flex justify-between gap-4 py-1.5 text-[13px] border-b border-slate-100 last:border-0">
    <span className="text-slate-500">{k}</span>
    <span className="font-medium text-slate-900 text-right" data-testid={testid}>{v}</span>
  </div>
);

export function ReasonDialog({ open, onOpenChange, title, description, onConfirm, confirmText = "Confirmar", testid = "reason" }) {
  const [txt, setTxt] = useState("");
  useEffect(() => {
    if (open) setTxt("");
  }, [open]);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent data-testid={`${testid}-dialog`}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description && <DialogDescription>{description}</DialogDescription>}
        </DialogHeader>
        <Field label="Motivo (obligatorio)">
          <Textarea data-testid={`${testid}-input`} value={txt} onChange={(e) => setTxt(e.target.value)} rows={3} />
        </Field>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>Cancelar</Button>
          <Button data-testid={`${testid}-confirm`} disabled={!txt.trim()} onClick={() => onConfirm(txt)} className="bg-[#1e3a5f] hover:bg-[#162c49]">
            {confirmText}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function useList(path, deps = []) {
  const [data, setData] = useState(null);
  const seq = useRef(0);
  const load = () => {
    const n = ++seq.current;
    return api.get(path).then((r) => { if (n === seq.current) setData(r.data); }).catch(() => { if (n === seq.current) setData(null); });
  };
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);
  return [data, load];
}

export const TextInput = (props) => <Input {...props} className={`h-[34px] text-[13px] ${props.className || ""}`} />;

export const Th = ({ children, right, className = "" }) => (
  <th className={`h-9 px-3 text-[11px] font-semibold uppercase tracking-wide text-slate-500 bg-[#eaedf2] ${right ? "text-right" : "text-left"} ${className}`}>{children}</th>
);
export const Td = ({ children, right, className = "", ...rest }) => (
  <td {...rest} className={`px-3 py-2 text-[13px] border-b border-slate-100 align-top ${right ? "text-right tabular-nums" : ""} ${className}`}>{children}</td>
);
export const Table = ({ children, testid }) => (
  <div className="overflow-x-auto">
    <table data-testid={testid} className="w-full border-collapse">{children}</table>
  </div>
);
