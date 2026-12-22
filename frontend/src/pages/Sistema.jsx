import { useState } from "react";
import { toast } from "sonner";
import { Plus, Pencil, HardDriveDownload, ShieldCheck, RotateCcw, FileJson, Save } from "lucide-react";
import { api, errMsg, fdatetime, downloadJson } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import { PageHeader, Card, Field, TextInput, NativeSelect, StatusBadge, Empty, Table, Th, Td, useList } from "@/components/common";

const ROLES = [{ v: "admin", l: "Administrador" }, { v: "editor", l: "Introducción de datos" }, { v: "consulta", l: "Consulta" }];

function Usuarios() {
  const [items, reload] = useList("/auth/usuarios");
  const [u, setU] = useState(null);
  const save = async () => {
    try { if (u.id) await api.put(`/auth/usuarios/${u.id}`, u); else await api.post("/auth/usuarios", u); toast.success("Usuario guardado"); setU(null); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="Usuarios y perfiles" action={<Button size="sm" data-testid="user-new-button" onClick={() => setU({ rol: "editor", activo: true, ver_datos_sensibles: false })} className="bg-[#1e3a5f] hover:bg-[#162c49]"><Plus /> Nuevo usuario</Button>}>
      <Table testid="usuarios-table">
        <thead><tr><Th>Usuario</Th><Th>Nombre</Th><Th>Perfil</Th><Th>Datos sensibles</Th><Th>Estado</Th><Th /></tr></thead>
        <tbody>{(items || []).map((x) => (
          <tr key={x.id}><Td className="font-medium">{x.username}</Td><Td>{x.nombre}</Td><Td><StatusBadge s={x.rol} /></Td><Td>{x.ver_datos_sensibles ? "Sí" : "No"}</Td><Td><StatusBadge s={x.activo ? "activo" : "anulado"} /></Td>
            <Td right><button data-testid={`user-edit-${x.username}`} onClick={() => setU({ ...x, password: "" })} className="p-1 hover:bg-slate-100 rounded"><Pencil className="h-3.5 w-3.5" /></button></Td></tr>
        ))}</tbody>
      </Table>
      <p className="text-[11px] text-slate-500 mt-2">Administrador: acceso completo. Introducción de datos: altas y modificaciones. Consulta: solo lectura. «Datos sensibles» controla el acceso a salarios y datos personales del personal (Fase 3).</p>
      <Dialog open={!!u} onOpenChange={() => setU(null)}>
        <DialogContent data-testid="user-dialog">
          <DialogHeader><DialogTitle>{u?.id ? "Editar usuario" : "Nuevo usuario"}</DialogTitle></DialogHeader>
          {u && (
            <div className="grid grid-cols-2 gap-3">
              <Field label="Usuario"><TextInput data-testid="user-username" disabled={!!u.id} value={u.username || ""} onChange={(e) => setU({ ...u, username: e.target.value })} /></Field>
              <Field label="Nombre"><TextInput data-testid="user-nombre" value={u.nombre || ""} onChange={(e) => setU({ ...u, nombre: e.target.value })} /></Field>
              <Field label="Perfil"><NativeSelect testid="user-rol" value={u.rol} onChange={(v) => setU({ ...u, rol: v })} options={ROLES} /></Field>
              <Field label={u.id ? "Nueva contraseña (opcional)" : "Contraseña (mín. 8)"}><TextInput data-testid="user-password" type="password" value={u.password || ""} onChange={(e) => setU({ ...u, password: e.target.value })} /></Field>
              <label className="flex items-center gap-2 text-[13px]"><input type="checkbox" checked={!!u.ver_datos_sensibles} onChange={(e) => setU({ ...u, ver_datos_sensibles: e.target.checked })} /> Acceso a datos sensibles</label>
              <label className="flex items-center gap-2 text-[13px]"><input type="checkbox" checked={!!u.activo} onChange={(e) => setU({ ...u, activo: e.target.checked })} /> Activo</label>
            </div>
          )}
          <DialogFooter><Button data-testid="user-save-button" onClick={save} className="bg-[#1e3a5f] hover:bg-[#162c49]">Guardar</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}

function Copias() {
  const [data, reload] = useList("/backups");
  const [emp, reloadEmp] = useList("/empresa");
  const [dir, setDir] = useState(null);
  const [restore, setRestore] = useState(null);
  const [conf, setConf] = useState("");
  const [busy, setBusy] = useState(false);
  const make = async () => { setBusy(true); try { const r = await api.post("/backups", {}); toast.success(`Copia creada: ${r.data.archivo}`); reload(); } catch (e) { toast.error(errMsg(e)); } setBusy(false); };
  const verify = async (c) => { try { const r = await api.post(`/backups/${c.id}/verificar`); r.data.ok ? toast.success("Copia íntegra") : toast.error(r.data.errores.join("; ")); reload(); } catch (e) { toast.error(errMsg(e)); } };
  const askRestore = async (c) => { const r = await api.get(`/backups/${c.id}/impacto`); setConf(""); setRestore({ ...c, posteriores: r.data.facturas_posteriores }); };
  const doRestore = async () => { setBusy(true); try { const r = await api.post(`/backups/${restore.id}/restaurar`, { confirmacion: conf }); toast.success(`Restaurada. Copia previa: ${r.data.copia_previa}`); setRestore(null); reload(); } catch (e) { toast.error(errMsg(e)); } setBusy(false); };
  const saveDir = async () => { try { await api.put("/empresa", { backup_dir: dir ?? emp.backup_dir, backup_retener: Number(emp.backup_retener || 30) }); toast.success("Ubicación guardada"); reloadEmp(); reload(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-4">
      <Card title="Ubicación y política de copias">
        <div className="grid md:grid-cols-[1fr_auto] gap-3 items-end">
          <Field label="Carpeta de destino (puede ser una unidad externa, p. ej. E:\Copias)"><TextInput data-testid="backup-dir-input" placeholder={data?.carpeta} value={dir ?? emp?.backup_dir ?? ""} onChange={(e) => setDir(e.target.value)} /></Field>
          <Button variant="outline" data-testid="backup-dir-save" onClick={saveDir}><Save /> Guardar ubicación</Button>
        </div>
        <p className="text-[12px] text-slate-500 mt-2">Carpeta actual: <span className="font-mono" data-testid="backup-dir-current">{data?.carpeta}</span>. Copia automática diaria mientras la aplicación está en marcha (si el equipo estuvo apagado, se realiza al arrancar). Copia obligatoria previa a cada restauración y actualización. Se conservan las últimas {emp?.backup_retener || 30} copias automáticas.</p>
      </Card>
      <Card title="Historial de copias" action={<Button size="sm" disabled={busy} data-testid="backup-create-button" onClick={make} className="bg-[#1e3a5f] hover:bg-[#162c49]"><HardDriveDownload /> Copia manual ahora</Button>}>
        {data && data.copias.length === 0 ? <Empty text="Aún no hay copias" /> : (
          <Table testid="backups-table">
            <thead><tr><Th>Fecha</Th><Th>Tipo</Th><Th>Archivo</Th><Th right>Tamaño</Th><Th>Verificación</Th><Th /></tr></thead>
            <tbody>{(data?.copias || []).map((c) => (
              <tr key={c.id}><Td>{fdatetime(c.creado)}</Td><Td>{c.tipo.replace("_", " ")}</Td><Td className="font-mono text-[12px]">{c.archivo}</Td><Td right>{(c.tamano / 1024).toFixed(0)} KB</Td>
                <Td>{c.verificada ? <StatusBadge s={c.verificacion_ok ? "cobrada" : "vencida"} /> : "—"}</Td>
                <Td right><div className="flex justify-end gap-1">
                  <Button size="sm" variant="outline" data-testid={`backup-verify-${c.id}`} onClick={() => verify(c)}><ShieldCheck /> Verificar</Button>
                  <Button size="sm" variant="outline" data-testid={`backup-restore-${c.id}`} onClick={() => askRestore(c)}><RotateCcw /> Restaurar</Button>
                </div></Td></tr>
            ))}</tbody>
          </Table>
        )}
      </Card>
      <Dialog open={!!restore} onOpenChange={() => setRestore(null)}>
        <DialogContent data-testid="restore-dialog">
          <DialogHeader><DialogTitle>Restaurar copia</DialogTitle><DialogDescription>Se sustituirán todos los datos actuales por los de {restore?.archivo}. Antes se realizará automáticamente una copia de los datos actuales.</DialogDescription></DialogHeader>
          {restore?.posteriores?.length > 0 && <div className="rounded-md border border-red-300 bg-red-50 p-3 text-[13px] text-red-900" data-testid="restore-warning">Atención: hay {restore.posteriores.length} facturas emitidas después de esta copia ({restore.posteriores.slice(0, 6).join(", ")}…). Desaparecerán del sistema aunque ya se hayan expedido. Quedará constancia en el registro de eventos.</div>}
          <Field label="Escriba RESTAURAR para confirmar"><TextInput data-testid="restore-confirm-input" value={conf} onChange={(e) => setConf(e.target.value)} /></Field>
          <DialogFooter><Button disabled={conf !== "RESTAURAR" || busy} data-testid="restore-confirm-button" onClick={doRestore} className="bg-red-700 hover:bg-red-800">Restaurar</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function RegistroSIF() {
  const [regs] = useList("/sif/registros");
  const [evs] = useList("/sif/eventos");
  const [ver, setVer] = useState(null);
  const verify = async () => { const r = await api.post("/sif/verificar"); setVer(r.data); };
  return (
    <div className="space-y-4">
      <Card title="Registros de facturación VERI*FACTU" action={<div className="flex gap-2">
        <Button size="sm" variant="outline" data-testid="sif-export-button" onClick={() => downloadJson("/sif/exportar", "registros_facturacion.json")}><FileJson /> Exportar</Button>
        <Button size="sm" data-testid="sif-verify-button" onClick={verify} className="bg-[#1e3a5f] hover:bg-[#162c49]"><ShieldCheck /> Verificar integridad</Button></div>}>
        {ver && <div data-testid="sif-verify-result" className={`mb-3 rounded-md border p-3 text-[13px] ${ver.integra ? "border-emerald-200 bg-emerald-50 text-emerald-900" : "border-red-200 bg-red-50 text-red-900"}`}>{ver.integra ? `Cadena íntegra: ${ver.registros} registros y ${ver.eventos} eventos verificados.` : ver.errores.join("; ")}</div>}
        {regs && regs.length === 0 ? <Empty text="Sin registros" /> : (
          <Table testid="sif-registros-table">
            <thead><tr><Th>Nº</Th><Th>Tipo</Th><Th>Factura</Th><Th>Fecha</Th><Th>Tipo fact.</Th><Th right>Importe</Th><Th>Huella</Th><Th>Envío</Th></tr></thead>
            <tbody>{(regs || []).map((r) => <tr key={r.id}><Td>{r.secuencia}</Td><Td>{r.tipo_registro}</Td><Td className="font-medium">{r.NumSerieFactura}</Td><Td>{r.FechaExpedicionFactura}</Td><Td>{r.TipoFactura}</Td><Td right>{r.ImporteTotal}</Td><Td className="font-mono text-[11px]">{r.Huella.slice(0, 20)}…</Td><Td><StatusBadge s={r.estado_envio} /></Td></tr>)}</tbody>
          </Table>
        )}
      </Card>
      <Card title="Registro de eventos del sistema">
        <Table testid="sif-eventos-table">
          <thead><tr><Th>Nº</Th><Th>Fecha</Th><Th>Evento</Th><Th>Usuario</Th><Th>Detalle</Th></tr></thead>
          <tbody>{(evs || []).slice(0, 200).map((e) => <tr key={e.id}><Td>{e.secuencia}</Td><Td>{e.fecha.replace("T", " ").slice(0, 19)}</Td><Td>{e.tipo}</Td><Td>{e.usuario}</Td><Td className="text-[12px]">{e.detalle}</Td></tr>)}</tbody>
        </Table>
      </Card>
    </div>
  );
}

function Auditoria() {
  const [items] = useList("/auditoria");
  return (
    <Card title="Registro de modificaciones relevantes">
      <Table testid="auditoria-table">
        <thead><tr><Th>Fecha</Th><Th>Usuario</Th><Th>Acción</Th><Th>Entidad</Th><Th>Detalle</Th></tr></thead>
        <tbody>{(items || []).map((a) => <tr key={a.id}><Td>{fdatetime(a.fecha)}</Td><Td>{a.usuario}</Td><Td>{a.accion}</Td><Td>{a.entidad}</Td><Td className="text-[12px]">{a.detalle}</Td></tr>)}</tbody>
      </Table>
    </Card>
  );
}

export default function Sistema() {
  const { isAdmin } = useAuth();
  if (!isAdmin) return <div className="fade-in"><PageHeader title="Usuarios y copias de seguridad" /><Card><Empty text="Solo el administrador puede acceder a este apartado." /></Card></div>;
  return (
    <div className="fade-in">
      <PageHeader title="Usuarios y copias de seguridad" subtitle="Accesos, copias, registro de facturación y trazabilidad" />
      <Tabs defaultValue="usuarios">
        <TabsList>
          <TabsTrigger value="usuarios" data-testid="tab-usuarios">Usuarios</TabsTrigger>
          <TabsTrigger value="copias" data-testid="tab-copias">Copias de seguridad</TabsTrigger>
          <TabsTrigger value="sif" data-testid="tab-sif">Registro VERI*FACTU</TabsTrigger>
          <TabsTrigger value="auditoria" data-testid="tab-auditoria">Auditoría</TabsTrigger>
        </TabsList>
        <TabsContent value="usuarios" className="mt-4"><Usuarios /></TabsContent>
        <TabsContent value="copias" className="mt-4"><Copias /></TabsContent>
        <TabsContent value="sif" className="mt-4"><RegistroSIF /></TabsContent>
        <TabsContent value="auditoria" className="mt-4"><Auditoria /></TabsContent>
      </Tabs>
    </div>
  );
}
