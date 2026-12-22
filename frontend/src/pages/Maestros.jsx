import CrudPage from "@/components/CrudPage";
import { StatusBadge, Money, useList } from "@/components/common";
import { TIPO_CLIENTE, CATEGORIAS_SERVICIO, UNIDADES, TRATAMIENTOS, CAUSAS_EXENCION } from "@/lib/api";

const tipoLbl = Object.fromEntries(TIPO_CLIENTE.map((t) => [t.v, t.l]));
const activo = { k: "activo", l: "Activo", type: "checkbox", hint: "Activo" };

export function ClientesPage() {
  return (
    <CrudPage
      title="Clientes" subtitle="Comunidades de propietarios, empresas, particulares y otros" endpoint="/m/clientes" testid="clientes"
      rowLink={(c) => `/clientes/${c.id}`} defaults={{ tipo: "comunidad", activo: true, pais: "España", contactos: [] }}
      fields={[
        { k: "nombre", l: "Nombre o razón social", required: true, span: 2 },
        { k: "tipo", l: "Tipo", type: "select", options: TIPO_CLIENTE, placeholder: undefined },
        { k: "nif", l: "CIF/NIF" },
        { k: "direccion", l: "Domicilio fiscal", span: 2 },
        { k: "cp", l: "Código postal" }, { k: "poblacion", l: "Población" }, { k: "provincia", l: "Provincia" }, { k: "pais", l: "País" },
        { k: "telefono", l: "Teléfono" }, { k: "email", l: "Correo electrónico" },
        { k: "contactos", l: "Contactos", type: "contacts" },
        { k: "observaciones", l: "Observaciones", type: "textarea" }, activo,
      ]}
      columns={[
        { l: "Nombre", render: (c) => <span className="font-medium text-slate-900">{c.nombre}</span> },
        { l: "Tipo", render: (c) => tipoLbl[c.tipo] || "—" }, { k: "nif", l: "CIF/NIF" }, { k: "poblacion", l: "Población" },
        { k: "telefono", l: "Teléfono" }, { l: "Estado", render: (c) => <StatusBadge s={c.activo === false ? "anulado" : "activo"} /> },
      ]}
    />
  );
}

export function LugaresPage() {
  const [clientes] = useList("/m/clientes");
  const opts = (clientes || []).map((c) => ({ v: c.id, l: c.nombre }));
  const name = Object.fromEntries(opts.map((o) => [o.v, o.l]));
  return (
    <CrudPage
      title="Lugares de trabajo" subtitle="Ubicaciones físicas donde se prestan los servicios" endpoint="/m/lugares" testid="lugares" defaults={{ activo: true }}
      fields={[
        { k: "cliente_id", l: "Cliente", type: "select", options: opts, required: true, span: 2 },
        { k: "nombre", l: "Nombre del lugar", required: true, span: 2 },
        { k: "direccion", l: "Dirección", span: 2 }, { k: "cp", l: "Código postal" }, { k: "poblacion", l: "Población" },
        { k: "provincia", l: "Provincia" }, { k: "tipo", l: "Tipo (edificio, nave, local…)" },
        { k: "observaciones", l: "Observaciones", type: "textarea" }, activo,
      ]}
      columns={[
        { l: "Lugar", render: (x) => <span className="font-medium text-slate-900">{x.nombre}</span> },
        { l: "Cliente", render: (x) => name[x.cliente_id] || "—" }, { k: "direccion", l: "Dirección" }, { k: "poblacion", l: "Población" },
      ]}
    />
  );
}

export function CatalogoPage() {
  return (
    <CrudPage
      title="Catálogo de servicios" subtitle="Precios de referencia. Cambiarlos no altera documentos ya creados." endpoint="/m/catalogo" testid="catalogo"
      defaults={{ unidad: "servicio", tipo_iva: 21, tratamiento_iva: "sujeto", categoria: "Mantenimiento", activo: true }}
      toPayload={(f) => ({ ...f, precio: Number(f.precio || 0), tipo_iva: Number(f.tipo_iva || 0) })}
      fields={[
        { k: "codigo", l: "Código" }, { k: "categoria", l: "Categoría", type: "select", options: CATEGORIAS_SERVICIO.map((c) => ({ v: c, l: c })), placeholder: undefined },
        { k: "descripcion", l: "Descripción", required: true, span: 2 },
        { k: "unidad", l: "Unidad", type: "select", options: UNIDADES.map((u) => ({ v: u, l: u })), placeholder: undefined },
        { k: "precio", l: "Precio habitual (sin IVA)", type: "number" },
        { k: "tratamiento_iva", l: "Tratamiento IVA", type: "select", options: TRATAMIENTOS, placeholder: undefined },
        { k: "tipo_iva", l: "Tipo IVA %", type: "number", hidden: (f) => f.tratamiento_iva !== "sujeto" },
        { k: "causa_exencion", l: "Causa de exención", type: "select", options: CAUSAS_EXENCION.map((c) => ({ v: c, l: c })), hidden: (f) => f.tratamiento_iva !== "exento" },
        { k: "observaciones", l: "Observaciones", type: "textarea" }, activo,
      ]}
      columns={[
        { k: "codigo", l: "Código" }, { l: "Descripción", render: (x) => <span className="font-medium">{x.descripcion}</span> },
        { k: "categoria", l: "Categoría" }, { k: "unidad", l: "Unidad" }, { l: "Precio", right: true, render: (x) => <Money v={x.precio} /> },
        { l: "IVA", render: (x) => (x.tratamiento_iva === "sujeto" ? `${x.tipo_iva}%` : x.tratamiento_iva) },
      ]}
    />
  );
}

export function ProveedoresPage() {
  return (
    <CrudPage
      title="Proveedores" subtitle="Proveedores y subcontratistas" endpoint="/m/proveedores" testid="proveedores" defaults={{ activo: true }}
      fields={[
        { k: "nombre", l: "Nombre o razón social", required: true, span: 2 }, { k: "nif", l: "CIF/NIF" }, { k: "telefono", l: "Teléfono" },
        { k: "email", l: "Correo" }, { k: "direccion", l: "Dirección" }, { k: "observaciones", l: "Observaciones", type: "textarea" }, activo,
      ]}
      columns={[{ l: "Nombre", render: (x) => <span className="font-medium">{x.nombre}</span> }, { k: "nif", l: "CIF/NIF" }, { k: "telefono", l: "Teléfono" }, { k: "email", l: "Correo" }]}
    />
  );
}
