import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import { Field, TextInput, StatusBadge } from "@/components/common";

const EMPTY = { actual: "", nueva: "", repetir: "" };

export const ProfileDialog = ({ open, onOpenChange }) => {
  const { user } = useAuth();
  const [f, setF] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const close = (v) => { if (!v) setF(EMPTY); onOpenChange(v); };
  const save = async () => {
    if (f.nueva.length < 8) return toast.error("La nueva contraseña debe tener al menos 8 caracteres");
    if (f.nueva !== f.repetir) return toast.error("Las contraseñas nuevas no coinciden");
    setBusy(true);
    try {
      await api.post("/auth/password", { actual: f.actual, nueva: f.nueva });
      toast.success("Contraseña cambiada. Úsela a partir del próximo acceso.");
      close(false);
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent className="max-w-md" data-testid="profile-dialog">
        <DialogHeader>
          <DialogTitle>Mi perfil</DialogTitle>
          <DialogDescription>{user?.nombre} · usuario <b>{user?.username}</b> <StatusBadge s={user?.rol} /></DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <Field label="Contraseña actual"><TextInput type="password" autoComplete="current-password" data-testid="profile-current-password" value={f.actual} onChange={set("actual")} /></Field>
          <Field label="Nueva contraseña (mínimo 8 caracteres)"><TextInput type="password" autoComplete="new-password" data-testid="profile-new-password" value={f.nueva} onChange={set("nueva")} /></Field>
          <Field label="Repetir nueva contraseña"><TextInput type="password" autoComplete="new-password" data-testid="profile-repeat-password" value={f.repetir} onChange={set("repetir")} /></Field>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => close(false)}>Cancelar</Button>
          <Button data-testid="profile-save-password" disabled={busy || !f.actual} onClick={save} className="bg-[#1e3a5f] hover:bg-[#162c49]">Cambiar contraseña</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
