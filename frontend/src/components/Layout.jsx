import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  LayoutDashboard, Users, MapPin, BookOpen, FileText, HardHat, Repeat, Receipt, Wallet, UserCog, ShoppingCart, Building2,
  BarChart3, Settings, ShieldCheck, Search, LogOut, Menu, Truck, KeyRound,
} from "lucide-react";
import { ProfileDialog } from "@/components/ProfileDialog";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/common";

const NAV = [
  ["/", "Panel principal", LayoutDashboard],
  ["/clientes", "Clientes", Users],
  ["/lugares", "Lugares de trabajo", MapPin],
  ["/catalogo", "Catálogo de servicios", BookOpen],
  ["/presupuestos", "Presupuestos", FileText],
  ["/trabajos", "Trabajos y obras", HardHat],
  ["/contratos", "Contratos recurrentes", Repeat],
  ["/facturas", "Facturación", Receipt],
  ["/cobros", "Cobros", Wallet],
  ["/personal", "Personal", UserCog],
  ["/gastos", "Gastos de explotación", ShoppingCart],
  ["/central", "CENTRAL", Building2],
  ["/proveedores", "Proveedores", Truck],
  ["/informes", "Informes", BarChart3],
  ["/configuracion", "Configuración", Settings],
  ["/sistema", "Usuarios y copias", ShieldCheck],
];

function GlobalSearch() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState([]);
  const nav = useNavigate();
  const t = useRef();
  useEffect(() => {
    clearTimeout(t.current);
    if (q.trim().length < 2) {
      setRes([]);
      return;
    }
    t.current = setTimeout(() => api.get("/buscar", { params: { q } }).then((r) => setRes(r.data)), 250);
  }, [q]);
  return (
    <div className="relative w-full max-w-md">
      <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
      <input
        data-testid="global-search-input"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Buscar cliente, presupuesto, trabajo o factura…"
        className="h-[34px] w-full rounded-md border border-slate-300 bg-white pl-8 pr-3 text-[13px] focus:outline-none focus:ring-2 focus:ring-[#1e3a5f]/30"
      />
      {res.length > 0 && (
        <div className="absolute z-50 mt-1 w-full rounded-md border border-slate-200 bg-white shadow-lg" data-testid="global-search-results">
          {res.map((r, i) => (
            <button
              key={i}
              data-testid={`search-result-${i}`}
              onClick={() => { nav(r.url); setQ(""); }}
              className="flex w-full items-center gap-3 px-3 py-2 text-left text-[13px] hover:bg-slate-50"
            >
              <span className="w-20 text-[11px] text-slate-400">{r.tipo}</span>
              <span className="font-medium">{r.titulo}</span>
              <span className="truncate text-slate-500">{r.sub}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Layout() {
  const { user, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const [profile, setProfile] = useState(false);
  return (
    <div className="app-shell min-h-screen bg-[#f4f6f9] text-slate-800">
      <aside className={`fixed inset-y-0 left-0 z-40 w-[240px] bg-white border-r border-slate-200 flex flex-col transition-transform duration-200 ${open ? "translate-x-0" : "-translate-x-full"} lg:translate-x-0`}>
        <div className="px-5 py-4 border-b border-slate-200">
          <div className="text-[15px] font-semibold text-[#1e3a5f] tracking-tight">Gestión Integral</div>
          <div className="text-[11px] text-slate-400">Servicios · Obras · Facturación</div>
        </div>
        <nav className="flex-1 overflow-y-auto px-2 py-3 space-y-0.5">
          {NAV.map(([to, label, Icon]) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={() => setOpen(false)}
              data-testid={`nav-${to === "/" ? "panel" : to.slice(1)}`}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-3 py-2 text-[13px] transition-colors ${isActive ? "bg-[#e0ecfb] text-[#0c2340] font-medium" : "text-slate-600 hover:bg-slate-50"}`
              }
            >
              <Icon className="h-4 w-4 shrink-0" strokeWidth={1.75} />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-slate-200 px-4 py-3 flex items-center justify-between">
          <button data-testid="profile-button" onClick={() => setProfile(true)} title="Mi perfil y contraseña" className="min-w-0 text-left rounded-md -mx-1 px-1 py-0.5 hover:bg-slate-100">
            <div className="text-[13px] font-medium truncate" data-testid="current-user-name">{user?.nombre}</div>
            <StatusBadge s={user?.rol} testid="current-user-role" />
          </button>
          <button data-testid="profile-password-button" onClick={() => setProfile(true)} title="Cambiar contraseña" className="ml-auto p-2 rounded-md text-slate-500 hover:bg-slate-100">
            <KeyRound className="h-4 w-4" />
          </button>
          <button data-testid="logout-button" onClick={signOut} title="Cerrar sesión" className="p-2 rounded-md text-slate-500 hover:bg-slate-100">
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </aside>
      <ProfileDialog open={profile} onOpenChange={setProfile} />
      {open && <div className="fixed inset-0 z-30 bg-black/20 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="lg:pl-[240px]">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-slate-200 bg-white/90 backdrop-blur px-5 h-14">
          <button className="lg:hidden p-2 -ml-2" onClick={() => setOpen(true)} data-testid="mobile-menu-button">
            <Menu className="h-5 w-5" />
          </button>
          <GlobalSearch />
          <div className="ml-auto hidden md:flex items-center gap-2 text-[11px] text-slate-500">
            <span className="h-2 w-2 rounded-full bg-emerald-500" /> Funcionamiento local
          </div>
        </header>
        <main className="mx-auto max-w-[1440px] px-5 py-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
