import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Plus, Pencil, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { PageHeader, Field, NativeSelect, TextInput, Card, Empty, Table, Th, Td, useList } from "@/components/common";

function ContactsEditor({ value = [], onChange }) {
  const upd = (i, k, v) => onChange(value.map((c, j) => (j === i ? { ...c, [k]: v } : c)));
  return (
    <div className="space-y-2">
      {value.map((c, i) => (
        <div key={i} className="grid grid-cols-[1fr_1fr_1fr_1fr_auto] gap-2">
          {["nombre", "cargo", "telefono", "email"].map((k) => (
            <TextInput key={k} placeholder={k[0].toUpperCase() + k.slice(1)} value={c[k] || ""} onChange={(e) => upd(i, k, e.target.value)} data-testid={`contact-${i}-${k}`} />
          ))}
          <Button type="button" variant="ghost" size="icon" onClick={() => onChange(value.filter((_, j) => j !== i))}><Trash2 /></Button>
        </div>
      ))}
      <Button type="button" variant="outline" size="sm" data-testid="add-contact-button" onClick={() => onChange([...value, {}])}>
        <Plus /> Añadir contacto
      </Button>
    </div>
  );
}

export function EntityForm({ fields, form, setForm }) {
  const set = (k, v) => setForm({ ...form, [k]: v });
  return (
    <div className="grid grid-cols-2 gap-3">
      {fields.filter((f) => !f.hidden || !f.hidden(form)).map((f) => {
        const common = { "data-testid": `field-${f.k}` };
        let input;
        if (f.type === "select") input = <NativeSelect testid={`field-${f.k}`} value={form[f.k]} onChange={(v) => set(f.k, v)} options={f.options} placeholder={f.placeholder ?? "—"} />;
        else if (f.type === "textarea") input = <Textarea {...common} rows={3} className="text-[13px]" value={form[f.k] || ""} onChange={(e) => set(f.k, e.target.value)} />;
        else if (f.type === "checkbox") input = (
          <label className="flex items-center gap-2 h-[34px] text-[13px]">
            <input type="checkbox" {...common} checked={!!form[f.k]} onChange={(e) => set(f.k, e.target.checked)} /> {f.hint || "Sí"}
          </label>
        );
        else if (f.type === "contacts") input = <ContactsEditor value={form[f.k] || []} onChange={(v) => set(f.k, v)} />;
        else input = <TextInput {...common} type={f.type || "text"} step={f.type === "number" ? "0.01" : undefined} value={form[f.k] ?? ""} onChange={(e) => set(f.k, e.target.value)} />;
        return <Field key={f.k} label={f.l + (f.required ? " *" : "")} className={f.span === 2 || ["textarea", "contacts"].includes(f.type) ? "col-span-2" : ""}>{input}</Field>;
      })}
    </div>
  );
}

export default function CrudPage({ title, subtitle, endpoint, fields, columns, testid, rowLink, defaults = {}, query = "", toPayload = (x) => x, headerExtra }) {
  const [items, reload] = useList(endpoint + query);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({});
  const [q, setQ] = useState("");
  const { canWrite } = useAuth();
  const nav = useNavigate();

  const openNew = () => { setForm({ ...defaults }); setOpen(true); };
  const openEdit = (it, e) => { e.stopPropagation(); setForm({ ...it }); setOpen(true); };
  const save = async () => {
    for (const f of fields) if (f.required && !form[f.k]) return toast.error(`Falta: ${f.l}`);
    try {
      const payload = toPayload(form);
      if (form.id) await api.put(`${endpoint}/${form.id}`, payload);
      else await api.post(endpoint, payload);
      toast.success("Guardado");
      setOpen(false);
      reload();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const del = async (it, e) => {
    e.stopPropagation();
    if (!window.confirm("¿Eliminar este registro?")) return;
    try { await api.delete(`${endpoint}/${it.id}`); toast.success("Eliminado"); reload(); } catch (err) { toast.error(errMsg(err)); }
  };
  const filtered = (items || []).filter((it) => !q || JSON.stringify(it).toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="fade-in">
      <PageHeader title={title} subtitle={subtitle}>
        {headerExtra}
        {canWrite && <Button data-testid={`${testid}-new-button`} onClick={openNew} className="bg-[#1e3a5f] hover:bg-[#162c49] h-[34px]"><Plus /> Nuevo</Button>}
      </PageHeader>
      <Card>
        <div className="p-3 border-b border-slate-200">
          <TextInput data-testid={`${testid}-filter`} placeholder="Filtrar…" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-xs" />
        </div>
        {items && filtered.length === 0 ? <Empty /> : (
          <Table testid={`${testid}-table`}>
            <thead><tr>{columns.map((c) => <Th key={c.l} right={c.right}>{c.l}</Th>)}<Th /></tr></thead>
            <tbody>
              {filtered.map((it) => (
                <tr key={it.id} data-testid={`${testid}-row-${it.id}`} onClick={() => rowLink && nav(rowLink(it))} className={`${rowLink ? "cursor-pointer" : ""} hover:bg-slate-50`}>
                  {columns.map((c) => <Td key={c.l} right={c.right}>{c.render ? c.render(it) : it[c.k] ?? "—"}</Td>)}
                  <Td right className="w-24">
                    {canWrite && (
                      <div className="flex justify-end gap-1">
                        <button data-testid={`${testid}-edit-${it.id}`} onClick={(e) => openEdit(it, e)} className="p-1.5 rounded hover:bg-slate-100"><Pencil className="h-3.5 w-3.5" /></button>
                        <button data-testid={`${testid}-delete-${it.id}`} onClick={(e) => del(it, e)} className="p-1.5 rounded hover:bg-red-50 text-red-700"><Trash2 className="h-3.5 w-3.5" /></button>
                      </div>
                    )}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid={`${testid}-dialog`}>
          <DialogHeader><DialogTitle>{form.id ? "Editar" : "Nuevo"} — {title}</DialogTitle></DialogHeader>
          <EntityForm fields={fields} form={form} setForm={setForm} />
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>Cancelar</Button>
            <Button data-testid={`${testid}-save-button`} onClick={save} className="bg-[#1e3a5f] hover:bg-[#162c49]">Guardar</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
