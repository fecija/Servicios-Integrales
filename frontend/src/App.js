import "@/App.css";
import "@fontsource/plus-jakarta-sans/400.css";
import "@fontsource/plus-jakarta-sans/500.css";
import "@fontsource/plus-jakarta-sans/600.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import Layout from "@/components/Layout";
import Login from "@/pages/Login";
import Dashboard from "@/pages/Dashboard";
import { ClientesPage, LugaresPage, CatalogoPage, ProveedoresPage } from "@/pages/Maestros";
import ClienteDetalle from "@/pages/ClienteDetalle";
import { PresupuestosList, PresupuestoEditor } from "@/pages/Presupuestos";
import { TrabajosList, TrabajoDetalle } from "@/pages/Trabajos";
import ContratosPage from "@/pages/Contratos";
import { FacturasList, FacturaPage } from "@/pages/Facturas";
import CobrosPage from "@/pages/Cobros";
import GastosPage from "@/pages/Gastos";
import Configuracion from "@/pages/Configuracion";
import Sistema from "@/pages/Sistema";
import { PageHeader, Card } from "@/components/common";

const Proximamente = ({ title, fase, items }) => (
  <div className="fade-in">
    <PageHeader title={title} subtitle={`Se desarrollará en la ${fase}, tras validar las fases 1 y 2.`} />
    <Card title="Contenido previsto" testid="proximamente-card">
      <ul className="list-disc pl-5 text-[13px] text-slate-600 space-y-1">{items.map((i) => <li key={i}>{i}</li>)}</ul>
    </Card>
  </div>
);

function Protected({ children }) {
  const { user, loading } = useAuth();
  if (loading) return null;
  return user ? children : <Navigate to="/login" replace />;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<Protected><Layout /></Protected>}>
            <Route index element={<Dashboard />} />
            <Route path="clientes" element={<ClientesPage />} />
            <Route path="clientes/:id" element={<ClienteDetalle />} />
            <Route path="lugares" element={<LugaresPage />} />
            <Route path="catalogo" element={<CatalogoPage />} />
            <Route path="proveedores" element={<ProveedoresPage />} />
            <Route path="presupuestos" element={<PresupuestosList />} />
            <Route path="presupuestos/:id" element={<PresupuestoEditor />} />
            <Route path="trabajos" element={<TrabajosList />} />
            <Route path="trabajos/:id" element={<TrabajoDetalle />} />
            <Route path="contratos" element={<ContratosPage />} />
            <Route path="facturas" element={<FacturasList />} />
            <Route path="facturas/:id" element={<FacturaPage />} />
            <Route path="cobros" element={<CobrosPage />} />
            <Route path="gastos" element={<GastosPage ambito="explotacion" />} />
            <Route path="central" element={<GastosPage key="central" ambito="central" />} />
            <Route path="personal" element={<Proximamente title="Personal" fase="Fase 3" items={["Fichas de trabajadores (EXPLOTACIÓN / CENTRAL)", "Salario, complementos, horas extra y otros conceptos", "% de Seguridad Social general, por trabajador y por periodo", "Asignación exclusiva, compartida o sin imputar", "Cierre mensual con copia histórica de costes y asignaciones", "Acceso restringido a datos sensibles"]} />} />
            <Route path="informes" element={<Proximamente title="Informes" fase="Fase 4" items={["Informe por presupuesto, obra o trabajo", "Informe por lugar de trabajo (continuados y puntuales por separado)", "Informe general de empresa (estructura A–F)", "Informes de personal, cobros y saldos", "Comparativas entre periodos", "Exportación a PDF y Excel"]} />} />
            <Route path="configuracion" element={<Configuracion />} />
            <Route path="sistema" element={<Sistema />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
      <Toaster position="top-right" richColors />
    </AuthProvider>
  );
}
