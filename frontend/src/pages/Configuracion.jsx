import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Save, Upload, Plus } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { PageHeader, Card, Field, TextInput, NativeSelect, Table, Th, Td, StatusBadge, useList } from "@/components/common";

const F = [
  ["nombre", "Nombre o razón social"], ["nombre_comercial", "Nombre comercial"], ["nif", "CIF/NIF"], ["domicilio_fiscal", "Domicilio fiscal"],
  ["direccion", "Dirección (si distinta)"], ["cp", "Código postal"], ["poblacion", "Población"], ["provincia", "Provincia"], ["telefono", "Teléfono"],
  ["email", "Correo electrónico"], ["web", "Web"], ["banco", "Banco"], ["iban", "IBAN"], ["registro_mercantil", "Datos registrales (Registro Mercantil)"],
];

function Series() {
  const [series, reload] = useList("/series");
  const [n, setN] = useState({ codigo: "", tipo: "factura", prefijo: "", descripcion: "" });
  const add = async () => { try { await api.post("/series", n); toast.success("Serie creada"); setN({ codigo: "", tipo: "factura", prefijo: "", descripcion: "" }); reload(); } catch (e) { toast.error(errMsg(e)); } };
  const upd = async (s, patch) => { try { await api.put(`/series/${s.id}`, { ...s, ...patch }); reload(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <Card title="Series y numeración" testid="series-card">
      <Table testid="series-table">
        <thead><tr><Th>Código</Th><Th>Tipo</Th><Th>Formato</Th><Th>Descripción</Th><Th right>Siguiente nº</Th><Th>Predeterminada</Th><Th>Activa</Th></tr></thead>
        <tbody>{(series || []).map((s) => (
          <tr key={s.id}>
            <Td className="font-medium">{s.codigo}</Td><Td>{s.tipo}</Td><Td className="font-mono text-[12px]">{s.prefijo}{new Date().getFullYear()}-{String(s.anio === new Date().getFullYear() ? s.siguiente : 1).padStart(4, "0")}</Td>
            <Td>{s.descripcion}</Td><Td right>{s.anio === new Date().getFullYear() ? s.siguiente : 1}</Td>
            <Td><input type="radio" checked={!!s.predeterminada} onChange={() => upd(s, { predeterminada: true })} /></Td>
            <Td><input type="checkbox" checked={s.activa} onChange={(e) => upd(s, { activa: e.target.checked })} /></Td>
          </tr>))}</tbody>
      </Table>
      <div className="grid grid-cols-5 gap-2 mt-3 items-end">
        <Field label="Código"><TextInput data-testid="serie-codigo" value={n.codigo} onChange={(e) => setN({ ...n, codigo: e.target.value })} /></Field>
        <Field label="Tipo"><NativeSelect value={n.tipo} onChange={(v) => setN({ ...n, tipo: v })} options={["factura", "rectificativa", "presupuesto", "trabajo", "contrato"].map((t) => ({ v: t, l: t }))} /></Field>
        <Field label="Prefijo"><TextInput value={n.prefijo} onChange={(e) => setN({ ...n, prefijo: e.target.value })} /></Field>
        <Field label="Descripción"><TextInput value={n.descripcion} onChange={(e) => setN({ ...n, descripcion: e.target.value })} /></Field>
        <Button variant="outline" data-testid="serie-add-button" onClick={add}><Plus /> Añadir serie</Button>
      </div>
      <p className="text-[11px] text-slate-500 mt-2">La numeración es correlativa por serie y año, y solo se consume al emitir. Las series con facturas emitidas no pueden eliminarse.</p>
    </Card>
  );
}

function LecturaIA() {
  const [c, reload] = useList("/lectura/config");
  const [clave, setClave] = useState("");
  if (!c) return null;
  const guardar = async (patch) => { try { await api.put("/lectura/config", { activa: c.activa, ...patch }); setClave(""); toast.success("Lectura de facturas actualizada"); reload(); } catch (err) { toast.error(errMsg(err)); } };
  const estado = !c.libreria ? "Componente de IA no instalado en este equipo" : c.clave_configurada ? (c.origen_clave === "entorno" ? "Clave disponible en el sistema" : "Clave guardada en este equipo") : "Sin clave: solo lectura local (QR y PDF con texto)";
  return (
    <Card title="Lectura de facturas de proveedor">
      <div className="space-y-2 text-[13px]" data-testid="config-lectura">
        <label className="flex items-center gap-2"><input type="checkbox" data-testid="config-lectura-activa" checked={!!c.activa} onChange={(ev) => guardar({ activa: ev.target.checked })} /> Usar IA por Internet si la lectura local no basta</label>
        <div className="text-[12px] text-slate-600" data-testid="config-lectura-estado">{estado}</div>
        {c.origen_clave !== "entorno" && (
          <div className="flex gap-2">
            <TextInput type="password" autoComplete="off" data-testid="config-lectura-clave" placeholder="Clave universal (sk-emergent-…)" value={clave} onChange={(ev) => setClave(ev.target.value)} />
            <Button size="sm" variant="outline" data-testid="config-lectura-guardar" disabled={!clave.trim()} onClick={() => guardar({ clave })}>Guardar</Button>
          </div>
        )}
        {c.origen_clave === "configuracion" && <button className="text-[12px] text-red-700 underline" onClick={() => guardar({ borrar_clave: true })}>Eliminar la clave guardada</button>}
        <p className="text-[11px] text-slate-500">Primero se intenta leer en el ordenador (QR VERI*FACTU y texto del PDF). Solo si faltan datos se envía la factura al servicio de IA. Nada se guarda sin su revisión.</p>
      </div>
    </Card>
  );
}

export default function Configuracion() {
  const [e, setE] = useState(null);
  const [logoV, setLogoV] = useState(Date.now());
  const [logoUrl, setLogoUrl] = useState(null);
  const { isAdmin } = useAuth();
  useEffect(() => { api.get("/empresa").then((r) => setE({ ...r.data, tipos_iva_txt: (r.data.tipos_iva || []).join(", ") })); }, []);
  useEffect(() => { api.get("/empresa/logo", { responseType: "blob" }).then((r) => setLogoUrl(URL.createObjectURL(r.data))).catch(() => setLogoUrl(null)); }, [logoV]);
  if (!e) return null;
  const set = (k) => (ev) => setE({ ...e, [k]: ev.target.value });
  const save = async () => {
    try {
      const tipos = e.tipos_iva_txt.split(",").map((x) => Number(x.trim())).filter((x) => !Number.isNaN(x));
      await api.put("/empresa", { ...e, tipos_iva: tipos, ss_porcentaje: Number(e.ss_porcentaje), dias_vencimiento: Number(e.dias_vencimiento) });
      toast.success("Configuración guardada");
    } catch (err) { toast.error(errMsg(err)); }
  };
  const upload = async (file) => { const fd = new FormData(); fd.append("file", file); try { await api.post("/empresa/logo", fd); toast.success("Logotipo actualizado"); setLogoV(Date.now()); } catch (err) { toast.error(errMsg(err)); } };
  return (
    <div className="fade-in space-y-4">
      <PageHeader title="Configuración" subtitle="Datos de la empresa que aparecen en presupuestos, facturas e informes">
        {isAdmin && <Button data-testid="config-save-button" onClick={save} className="bg-[#1e3a5f] hover:bg-[#162c49] h-[34px]"><Save /> Guardar</Button>}
      </PageHeader>
      {!isAdmin && <div className="text-[13px] text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-3 py-2">Solo el administrador puede modificar la configuración.</div>}
      <div className="grid lg:grid-cols-[1fr_320px] gap-4">
        <Card title="Datos de la empresa">
          <fieldset disabled={!isAdmin} className="grid md:grid-cols-2 gap-3">
            {F.map(([k, l]) => <Field key={k} label={l}><TextInput data-testid={`config-${k}`} value={e[k] || ""} onChange={set(k)} /></Field>)}
          </fieldset>
        </Card>
        <div className="space-y-4">
          <Card title="Logotipo">
            <div className="h-28 flex items-center justify-center border border-dashed border-slate-300 rounded-md bg-slate-50 mb-3">
              {logoUrl ? <img src={logoUrl} alt="Logotipo" className="max-h-24 max-w-full" data-testid="config-logo-img" /> : <span className="text-[12px] text-slate-400">Sin logotipo</span>}
            </div>
            {isAdmin && <label className="inline-flex items-center gap-2 cursor-pointer text-[13px] text-[#1e3a5f]"><Upload className="h-4 w-4" /> Subir PNG o JPG<input data-testid="config-logo-input" type="file" accept="image/png,image/jpeg" className="hidden" onChange={(ev) => ev.target.files[0] && upload(ev.target.files[0])} /></label>}
          </Card>
          <Card title="Parámetros">
            <fieldset disabled={!isAdmin} className="space-y-3">
              <Field label="Tipos de IVA utilizados (%)"><TextInput data-testid="config-tipos-iva" value={e.tipos_iva_txt} onChange={set("tipos_iva_txt")} /></Field>
              <Field label="Días de vencimiento por defecto"><TextInput type="number" value={e.dias_vencimiento ?? 30} onChange={set("dias_vencimiento")} /></Field>
              <Field label="% Seguridad Social empresa (general)"><TextInput data-testid="config-ss" type="number" step="0.01" value={e.ss_porcentaje ?? ""} onChange={set("ss_porcentaje")} /></Field>
            </fieldset>
          </Card>
          <Card title="Sistema de facturación">
            <div className="text-[13px] space-y-1">
              <div>Modalidad: <StatusBadge s="activo" /> <b data-testid="config-modalidad">{e.modalidad_sif}</b></div>
              <div className="text-slate-500 text-[12px]">{e.sif_nombre} v{e.sif_version} · Instalación {e.sif_instalacion}</div>
            </div>
          </Card>
          {isAdmin && <LecturaIA />}
        </div>
      </div>
      <Card title="Textos de los documentos">
        <fieldset disabled={!isAdmin} className="grid md:grid-cols-2 gap-3">
          <Field label="Pie de factura"><Textarea rows={3} className="text-[13px]" value={e.texto_pie_factura || ""} onChange={set("texto_pie_factura")} /></Field>
          <Field label="Condiciones generales de presupuesto"><Textarea rows={3} className="text-[13px]" value={e.texto_presupuesto || ""} onChange={set("texto_presupuesto")} /></Field>
        </fieldset>
      </Card>
      {isAdmin && <Series />}
    </div>
  );
}
