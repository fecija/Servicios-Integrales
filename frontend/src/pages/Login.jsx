import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Field, TextInput } from "@/components/common";

export default function Login() {
  const [needsSetup, setNeedsSetup] = useState(null);
  const [f, setF] = useState({ username: "", password: "", nombre: "", password2: "", empresa_nombre: "", empresa_nif: "" });
  const [busy, setBusy] = useState(false);
  const { signIn, user } = useAuth();
  const nav = useNavigate();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  useEffect(() => {
    if (user) nav("/");
    api.get("/auth/status").then((r) => setNeedsSetup(r.data.needs_setup));
  }, [user, nav]);

  const submit = async (e) => {
    e.preventDefault();
    if (needsSetup && f.password !== f.password2) return toast.error("Las contraseñas no coinciden");
    setBusy(true);
    try {
      const r = needsSetup ? await api.post("/auth/setup", f) : await api.post("/auth/login", { username: f.username, password: f.password });
      signIn(r.data.token, r.data.user);
      nav("/");
    } catch (err) {
      toast.error(errMsg(err));
    } finally {
      setBusy(false);
    }
  };

  if (needsSetup === null) return null;
  return (
    <div className="min-h-screen grid lg:grid-cols-[1fr_520px] bg-[#f4f6f9]">
      <div className="hidden lg:flex flex-col justify-between bg-[#1e3a5f] text-white p-12">
        <div className="text-[15px] font-semibold tracking-tight">Gestión Integral</div>
        <div>
          <h1 className="text-4xl font-semibold leading-tight max-w-md">Control económico de cada trabajo, servicio y lugar.</h1>
          <p className="mt-4 text-[14px] text-blue-100/80 max-w-md">Presupuestos, obras, facturación VERI*FACTU, cobros y gastos en un único sistema que funciona en este ordenador.</p>
        </div>
        <div className="text-[11px] text-blue-100/60">Datos almacenados localmente · Sin conexión necesaria</div>
      </div>
      <div className="flex items-center justify-center p-8">
        <form onSubmit={submit} className="w-full max-w-sm space-y-4 fade-in" data-testid={needsSetup ? "setup-form" : "login-form"}>
          <div>
            <h2 className="text-[22px] font-semibold text-slate-900">{needsSetup ? "Configuración inicial" : "Acceso"}</h2>
            <p className="text-[13px] text-slate-500">{needsSetup ? "Cree el usuario administrador y los datos básicos de la empresa." : "Introduzca su usuario y contraseña."}</p>
          </div>
          {needsSetup && (
            <>
              <Field label="Razón social de la empresa"><TextInput data-testid="setup-empresa-nombre" value={f.empresa_nombre} onChange={set("empresa_nombre")} required /></Field>
              <Field label="CIF/NIF de la empresa"><TextInput data-testid="setup-empresa-nif" value={f.empresa_nif} onChange={set("empresa_nif")} required /></Field>
              <Field label="Nombre del administrador"><TextInput data-testid="setup-nombre" value={f.nombre} onChange={set("nombre")} required /></Field>
            </>
          )}
          <Field label="Usuario"><TextInput data-testid="login-username" value={f.username} onChange={set("username")} required autoFocus /></Field>
          <Field label="Contraseña"><TextInput data-testid="login-password" type="password" value={f.password} onChange={set("password")} required minLength={needsSetup ? 8 : undefined} /></Field>
          {needsSetup && <Field label="Repetir contraseña"><TextInput data-testid="setup-password2" type="password" value={f.password2} onChange={set("password2")} required /></Field>}
          <Button data-testid="login-submit" disabled={busy} className="w-full h-[38px] bg-[#1e3a5f] hover:bg-[#162c49]">
            {busy ? "Procesando…" : needsSetup ? "Crear administrador y empezar" : "Entrar"}
          </Button>
        </form>
      </div>
    </div>
  );
}
