import re
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Body
from fastapi.responses import Response
from bson import Binary
from core import db, new_id, now_iso, current_user, can_write, is_admin, audit

router = APIRouter(prefix="/api")

ENTITIES = {
    "clientes": {
        "fields": ["nombre", "tipo", "nif", "direccion", "cp", "poblacion", "provincia", "pais", "telefono", "email",
                   "contactos", "observaciones", "activo"],
        "required": ["nombre"], "search": ["nombre", "nif", "email"],
        "refs": [("lugares", "cliente_id"), ("presupuestos", "cliente_id"), ("facturas", "cliente_id"), ("trabajos", "cliente_id"), ("contratos", "cliente_id")],
    },
    "lugares": {
        "fields": ["cliente_id", "nombre", "direccion", "cp", "poblacion", "provincia", "tipo", "observaciones", "activo"],
        "required": ["cliente_id", "nombre"], "search": ["nombre", "direccion", "poblacion"],
        "refs": [("presupuestos", "lugar_id"), ("facturas", "lugar_id"), ("trabajos", "lugar_id"), ("contratos", "lugar_id"), ("gastos", "lugar_id")],
    },
    "catalogo": {
        "fields": ["codigo", "descripcion", "categoria", "unidad", "precio", "tipo_iva", "tratamiento_iva", "causa_exencion", "observaciones", "activo"],
        "required": ["descripcion"], "search": ["codigo", "descripcion", "categoria"], "refs": [],
    },
    "proveedores": {
        "fields": ["nombre", "nif", "direccion", "telefono", "email", "observaciones", "activo"],
        "required": ["nombre"], "search": ["nombre", "nif"], "refs": [("gastos", "proveedor_id")],
    },
}


def _check(name: str):
    if name not in ENTITIES:
        raise HTTPException(404, "Entidad desconocida")
    return ENTITIES[name]


@router.get("/m/{name}")
async def list_entity(name: str, q: str = "", cliente_id: str = "", user: dict = Depends(current_user)):
    cfg = _check(name)
    filt = {}
    if q:
        filt["$or"] = [{f: {"$regex": re.escape(q), "$options": "i"}} for f in cfg["search"]]
    if cliente_id:
        filt["cliente_id"] = cliente_id
    return await db[name].find(filt, {"_id": 0}).sort("nombre" if name != "catalogo" else "codigo", 1).to_list(5000)


@router.get("/m/{name}/{oid}")
async def get_entity(name: str, oid: str, user: dict = Depends(current_user)):
    _check(name)
    doc = await db[name].find_one({"id": oid}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "No encontrado")
    return doc


@router.post("/m/{name}")
async def create_entity(name: str, data: dict = Body(...), user: dict = Depends(can_write)):
    cfg = _check(name)
    doc = {k: data.get(k) for k in cfg["fields"] if k in data}
    for r in cfg["required"]:
        if not doc.get(r):
            raise HTTPException(400, f"El campo {r} es obligatorio")
    if "nif" in doc and doc["nif"]:
        doc["nif"] = doc["nif"].upper().strip()
    doc.setdefault("activo", True)
    doc.update({"id": new_id(), "creado": now_iso(), "modificado": now_iso()})
    await db[name].insert_one(dict(doc))
    await audit(user, "alta", name, doc["id"], doc.get("nombre") or doc.get("descripcion", ""))
    return doc


@router.put("/m/{name}/{oid}")
async def update_entity(name: str, oid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    cfg = _check(name)
    upd = {k: data.get(k) for k in cfg["fields"] if k in data}
    if upd.get("nif"):
        upd["nif"] = upd["nif"].upper().strip()
    upd["modificado"] = now_iso()
    res = await db[name].update_one({"id": oid}, {"$set": upd})
    if not res.matched_count:
        raise HTTPException(404, "No encontrado")
    await audit(user, "modificacion", name, oid, ", ".join(k for k in upd if k != "modificado"))
    return await db[name].find_one({"id": oid}, {"_id": 0})


@router.delete("/m/{name}/{oid}")
async def delete_entity(name: str, oid: str, user: dict = Depends(can_write)):
    cfg = _check(name)
    for coll, field in cfg["refs"]:
        if await db[coll].count_documents({field: oid}):
            raise HTTPException(400, f"No se puede eliminar: tiene {coll} asociados. Puede marcarlo como inactivo.")
    await db[name].delete_one({"id": oid})
    await audit(user, "baja", name, oid)
    return {"ok": True}


# ---------- Configuración de empresa ----------
EMPRESA_FIELDS = ["nombre", "nombre_comercial", "nif", "domicilio_fiscal", "direccion", "cp", "poblacion", "provincia",
                  "telefono", "email", "web", "iban", "banco", "tipos_iva", "ss_porcentaje", "dias_vencimiento",
                  "texto_pie_factura", "texto_presupuesto", "registro_mercantil", "backup_dir", "backup_retener"]


@router.get("/empresa")
async def get_empresa(user: dict = Depends(current_user)):
    return await db.empresa.find_one({"id": "empresa"}, {"_id": 0}) or {}


@router.put("/empresa")
async def update_empresa(data: dict = Body(...), user: dict = Depends(is_admin)):
    upd = {k: data[k] for k in EMPRESA_FIELDS if k in data}
    if upd.get("nif"):
        emitidas = await db.facturas.count_documents({"estado": {"$ne": "borrador"}})
        actual = await db.empresa.find_one({"id": "empresa"})
        if emitidas and actual.get("nif") and actual["nif"] != upd["nif"].upper():
            raise HTTPException(400, "No se puede cambiar el NIF del emisor con facturas ya emitidas")
        upd["nif"] = upd["nif"].upper().strip()
    await db.empresa.update_one({"id": "empresa"}, {"$set": upd})
    await audit(user, "modificacion", "empresa", "empresa", ", ".join(upd))
    return await db.empresa.find_one({"id": "empresa"}, {"_id": 0})


@router.post("/empresa/logo")
async def upload_logo(file: UploadFile = File(...), user: dict = Depends(is_admin)):
    if file.content_type not in ("image/png", "image/jpeg"):
        raise HTTPException(400, "El logotipo debe ser PNG o JPG")
    content = await file.read()
    if len(content) > 2_000_000:
        raise HTTPException(400, "El logotipo no puede superar 2 MB")
    await db.archivos.replace_one({"id": "logo"}, {"id": "logo", "tipo": "logo", "nombre": file.filename,
                                                   "content_type": file.content_type, "data": Binary(content), "creado": now_iso()}, upsert=True)
    await db.empresa.update_one({"id": "empresa"}, {"$set": {"logo": True}})
    await audit(user, "modificacion", "empresa", "empresa", "logotipo")
    return {"logo": True}


@router.get("/empresa/logo")
async def get_logo():
    f = await db.archivos.find_one({"id": "logo"})
    if not f:
        raise HTTPException(404, "Sin logotipo")
    return Response(bytes(f["data"]), media_type=f["content_type"])


@router.get("/series")
async def list_series(user: dict = Depends(current_user)):
    return await db.series.find({}, {"_id": 0}).sort("codigo", 1).to_list(200)


@router.post("/series")
async def create_series(data: dict = Body(...), user: dict = Depends(is_admin)):
    codigo = (data.get("codigo") or "").upper().strip()
    if not codigo or data.get("tipo") not in ("presupuesto", "factura", "rectificativa", "trabajo", "contrato"):
        raise HTTPException(400, "Código y tipo obligatorios")
    if await db.series.find_one({"codigo": codigo}):
        raise HTTPException(400, "Ya existe una serie con ese código")
    doc = {"id": new_id(), "codigo": codigo, "tipo": data["tipo"], "prefijo": data.get("prefijo") or codigo,
           "descripcion": data.get("descripcion", ""), "anio": None, "siguiente": 1, "activa": True, "predeterminada": False}
    await db.series.insert_one(dict(doc))
    await audit(user, "alta", "serie", doc["id"], codigo)
    return doc


@router.put("/series/{sid}")
async def update_series(sid: str, data: dict = Body(...), user: dict = Depends(is_admin)):
    serie = await db.series.find_one({"id": sid})
    if not serie:
        raise HTTPException(404, "No encontrada")
    upd = {"descripcion": data.get("descripcion", serie.get("descripcion")), "activa": bool(data.get("activa", True))}
    if data.get("predeterminada"):
        await db.series.update_many({"tipo": serie["tipo"]}, {"$set": {"predeterminada": False}})
        upd["predeterminada"] = True
    await db.series.update_one({"id": sid}, {"$set": upd})
    await audit(user, "modificacion", "serie", sid, serie["codigo"])
    return await db.series.find_one({"id": sid}, {"_id": 0})


@router.get("/auditoria")
async def list_audit(entidad: str = "", limit: int = 300, user: dict = Depends(is_admin)):
    filt = {"entidad": entidad} if entidad else {}
    return await db.auditoria.find(filt, {"_id": 0}).sort("fecha", -1).to_list(limit)


@router.get("/buscar")
async def search(q: str, user: dict = Depends(current_user)):
    rx = {"$regex": re.escape(q), "$options": "i"}
    out = []
    for c in await db.clientes.find({"$or": [{"nombre": rx}, {"nif": rx}]}, {"_id": 0}).to_list(8):
        out.append({"tipo": "Cliente", "titulo": c["nombre"], "sub": c.get("nif", ""), "url": f"/clientes/{c['id']}"})
    for p in await db.presupuestos.find({"$or": [{"numero": rx}, {"titulo": rx}, {"cliente_nombre": rx}]}, {"_id": 0}).to_list(8):
        out.append({"tipo": "Presupuesto", "titulo": p.get("numero") or "Borrador", "sub": p.get("titulo", ""), "url": f"/presupuestos/{p['id']}"})
    for t in await db.trabajos.find({"$or": [{"referencia": rx}, {"titulo": rx}, {"cliente_nombre": rx}]}, {"_id": 0}).to_list(8):
        out.append({"tipo": "Trabajo", "titulo": t["referencia"], "sub": t.get("titulo", ""), "url": f"/trabajos/{t['id']}"})
    for f in await db.facturas.find({"$or": [{"numero": rx}, {"cliente_snapshot.nombre": rx}]}, {"_id": 0}).to_list(8):
        out.append({"tipo": "Factura", "titulo": f.get("numero") or "Borrador", "sub": f["cliente_snapshot"].get("nombre", ""), "url": f"/facturas/{f['id']}"})
    return out
