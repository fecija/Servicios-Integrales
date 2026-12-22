import axios from "axios";

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
export const api = axios.create({ baseURL: API });

api.interceptors.request.use((cfg) => {
  const t = localStorage.getItem("gi_token");
  if (t) cfg.headers.Authorization = `Bearer ${t}`;
  return cfg;
});
api.interceptors.response.use(
  (r) => r,
  (e) => {
    if (e.response?.status === 401 && !e.config.url.includes("/auth/")) {
      localStorage.removeItem("gi_token");
      window.location.href = "/login";
    }
    return Promise.reject(e);
  }
);

export const errMsg = (e) => {
  const d = e?.response?.data?.detail;
  if (Array.isArray(d)) return d.map((x) => x.msg).join(", ");
  return d || e?.message || "Error inesperado";
};

const nf = new Intl.NumberFormat("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: "always" });
export const eur = (x) => `${nf.format(Number(x || 0))} €`;
export const fdate = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "—");
export const fdatetime = (iso) => (iso ? new Date(iso).toLocaleString("es-ES") : "—");
export const todayISO = () => new Date().toLocaleDateString("sv-SE");

export const monthRange = (ym) => {
  const [y, m] = ym.split("-").map(Number);
  const last = new Date(y, m, 0).getDate();
  return { desde: `${ym}-01`, hasta: `${ym}-${String(last).padStart(2, "0")}` };
};

export async function openPdf(path) {
  const r = await api.get(path, { responseType: "blob" });
  const url = URL.createObjectURL(r.data);
  window.open(url, "_blank");
}

export async function downloadJson(path, filename) {
  const r = await api.get(path);
  const blob = new Blob([JSON.stringify(r.data, null, 1)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
}

export const r2 = (x) => Math.round((Number(x) || 0) * 100 + 1e-9) / 100;

export function calcLineas(lineas) {
  const groups = {};
  const out = lineas.map((l) => {
    const trat = l.tratamiento_iva || "sujeto";
    const tipo = trat === "sujeto" ? Number(l.tipo_iva || 0) : 0;
    const importe = r2(Number(l.cantidad || 0) * Number(l.precio || 0) * (1 - Number(l.descuento || 0) / 100));
    const key = `${trat}|${tipo}|${l.causa_exencion || ""}`;
    groups[key] = r2((groups[key] || 0) + importe);
    return { ...l, importe };
  });
  const desglose = Object.entries(groups).map(([k, base]) => {
    const [trat, tipo, causa] = k.split("|");
    return { tratamiento_iva: trat, tipo_iva: Number(tipo), causa_exencion: causa, base, cuota: trat === "sujeto" ? r2((base * Number(tipo)) / 100) : 0 };
  });
  const base = r2(desglose.reduce((s, d) => s + d.base, 0));
  const cuota = r2(desglose.reduce((s, d) => s + d.cuota, 0));
  return { lineas: out, desglose, base, cuota, total: r2(base + cuota) };
}

export const TRATAMIENTOS = [
  { v: "sujeto", l: "Sujeto (con tipo)" },
  { v: "exento", l: "Exento" },
  { v: "isp", l: "Inversión sujeto pasivo" },
  { v: "no_sujeto", l: "No sujeto" },
];
export const CAUSAS_EXENCION = [
  "E1 - Art. 20 Ley 37/1992",
  "E2 - Art. 21 Ley 37/1992",
  "E3 - Art. 22 Ley 37/1992",
  "E4 - Arts. 23 y 24 Ley 37/1992",
  "E5 - Art. 25 Ley 37/1992",
  "E6 - Otros",
];
export const TIPO_CLIENTE = [
  { v: "comunidad", l: "Comunidad de propietarios" },
  { v: "empresa", l: "Empresa" },
  { v: "particular", l: "Particular" },
  { v: "administracion", l: "Administración pública" },
  { v: "otro", l: "Otro" },
];
export const CATEGORIAS_SERVICIO = ["Conserjería", "Jardinería", "Limpieza", "Mantenimiento", "Reparaciones", "Instalaciones", "Reformas", "Otros"];
export const UNIDADES = ["mes", "hora", "unidad", "servicio", "m²", "m", "ml", "kg", "partida", "día"];
export const CAT_LABEL = {
  materiales: "Materiales y suministros de obra",
  subcontratas: "Subcontrataciones",
  maquinaria: "Maquinaria y herramientas",
  vehiculos: "Vehículos y desplazamientos",
  otros_directos: "Otros gastos directos",
  alquileres: "Alquileres",
  suministros: "Suministros (luz, agua…)",
  telefonia: "Telefonía e Internet",
  seguros: "Seguros generales",
  administrativos: "Gastos administrativos",
  asesoria: "Asesoría y gestoría",
  otros_generales: "Otros gastos generales",
};
export const FORMAS_COBRO = [
  { v: "transferencia", l: "Transferencia" },
  { v: "efectivo", l: "Efectivo" },
  { v: "tarjeta", l: "Tarjeta" },
  { v: "cheque", l: "Cheque" },
  { v: "domiciliacion", l: "Domiciliación" },
  { v: "otro", l: "Otro" },
];
