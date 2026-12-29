from fastapi import APIRouter, Depends, HTTPException, Body, UploadFile, File
from fastapi.responses import Response
from bson import Binary
from core import db, new_id, now_iso, today, today_date, current_user, can_write, audit, r2

router = APIRouter(prefix="/api")

CATEGORIAS = {
    "explotacion": ["materiales", "subcontratas", "maquinaria", "vehiculos", "otros_directos"],
    "central": ["alquileres", "suministros", "telefonia", "seguros", "administrativos", "asesoria", "otros_generales"],
}
TRATAMIENTOS = ("sujeto", "exento", "no_sujeto", "isp", "sin_iva", "suplido")
FIELDS = ("fecha", "proveedor_id", "proveedor_nombre", "numero_justificante", "concepto", "total", "tratamiento_iva", "tipo_iva",
          "deducible", "ambito", "categoria", "trabajo_id", "presupuesto_id", "contrato_id", "lugar_id", "cliente_id",
          "estado_pago", "fecha_pago", "observaciones")


def calc_gasto(g: dict) -> dict:
    total = r2(g.get("total"))
    trat = g.get("tratamiento_iva") or "sujeto"
    tipo = float(g.get("tipo_iva") or 0) if trat in ("sujeto", "isp") else 0.0
    deducible = bool(g.get("deducible")) and trat in ("sujeto", "isp")
    if trat == "sujeto":
        base = r2(total / (1 + tipo / 100))
        cuota = r2(total - base)
        coste = base if deducible else total
    elif trat == "isp":
        base, cuota = total, r2(total * tipo / 100)
        coste = base if deducible else r2(base + cuota)
    else:
        base, cuota, coste = total, 0.0, total
    return {"total": total, "tratamiento_iva": trat, "tipo_iva": tipo, "deducible": deducible, "base": base, "cuota": cuota,
            "iva_deducible": cuota if deducible else 0.0, "iva_no_deducible": 0.0 if deducible else cuota, "coste": coste}


async def _payload(data: dict) -> dict:
    g = {k: data.get(k) for k in FIELDS}
    if not g.get("concepto") or not g.get("fecha"):
        raise HTTPException(400, "Fecha y concepto son obligatorios")
    if r2(g.get("total")) == 0:
        raise HTTPException(400, "Indique el importe total del justificante")
    if g.get("tratamiento_iva") not in TRATAMIENTOS:
        raise HTTPException(400, "Tratamiento de IVA no válido")
    ambito = g.get("ambito") or "explotacion"
    if ambito not in CATEGORIAS or g.get("categoria") not in CATEGORIAS[ambito]:
        raise HTTPException(400, "Categoría no válida para el ámbito")
    g["ambito"] = ambito
    if ambito == "central":
        for k in ("trabajo_id", "presupuesto_id", "contrato_id", "lugar_id", "cliente_id"):
            g[k] = None
    if g.get("trabajo_id"):
        t = await db.trabajos.find_one({"id": g["trabajo_id"]})
        if not t:
            raise HTTPException(400, "Trabajo no válido")
        g.update({"trabajo_referencia": t["referencia"], "cliente_id": t["cliente_id"], "lugar_id": t.get("lugar_id"),
                  "presupuesto_id": t.get("presupuesto_id")})
    elif g.get("presupuesto_id"):
        p = await db.presupuestos.find_one({"id": g["presupuesto_id"]})
        if not p or p["estado"] != "aprobado":
            raise HTTPException(400, "Solo se pueden imputar gastos a presupuestos aprobados")
        g.update({"presupuesto_numero": p["numero"], "cliente_id": p["cliente_id"], "lugar_id": p.get("lugar_id"), "trabajo_id": p.get("trabajo_id")})
    if g.get("contrato_id"):
        c = await db.contratos.find_one({"id": g["contrato_id"]})
        if not c:
            raise HTTPException(400, "Contrato no válido")
        g.update({"contrato_referencia": c["referencia"], "cliente_id": c["cliente_id"], "lugar_id": g.get("lugar_id") or c.get("lugar_id")})
    if g.get("proveedor_id"):
        pr = await db.proveedores.find_one({"id": g["proveedor_id"]})
        g["proveedor_nombre"] = pr["nombre"] if pr else g.get("proveedor_nombre")
    g["estado_pago"] = g.get("estado_pago") or "pagado"
    if g["estado_pago"] == "pagado" and not g.get("fecha_pago"):
        g["fecha_pago"] = g["fecha"]
    if g["estado_pago"] == "pendiente":
        g["fecha_pago"] = None
    g.update(calc_gasto(g))
    return g


@router.get("/gastos/categorias")
async def categorias(user: dict = Depends(current_user)):
    return CATEGORIAS


@router.post("/gastos/calcular")
async def calcular(data: dict = Body(...), user: dict = Depends(current_user)):
    return calc_gasto(data)


@router.get("/gastos")
async def list_gastos(ambito: str = "", desde: str = "", hasta: str = "", trabajo_id: str = "", categoria: str = "",
                      estado_pago: str = "", user: dict = Depends(current_user)):
    f = {"anulado": {"$ne": True}}
    for k, v in (("ambito", ambito), ("trabajo_id", trabajo_id), ("categoria", categoria), ("estado_pago", estado_pago)):
        if v:
            f[k] = v
    if desde or hasta:
        f["fecha"] = {k: v for k, v in (("$gte", desde), ("$lte", hasta)) if v}
    return await db.gastos.find(f, {"_id": 0}).sort("fecha", -1).to_list(20000)


@router.post("/gastos")
async def create_gasto(data: dict = Body(...), user: dict = Depends(can_write)):
    g = await _payload(data)
    g.update({"id": new_id(), "adjuntos": [], "anulado": False, "creado": now_iso(), "modificado": now_iso(), "usuario": user["username"]})
    if data.get("lectura"):
        g["lectura"] = {k: data["lectura"].get(k) for k in ("origen", "archivo")}
    await db.gastos.insert_one(dict(g))
    if data.get("archivo_id"):
        from lectura_facturas import vincular_archivo
        await vincular_archivo(data["archivo_id"], g["id"])
        g = await db.gastos.find_one({"id": g["id"]}, {"_id": 0})
    await audit(user, "alta", "gasto", g["id"], f"{g['concepto']} {g['total']}")
    return g


@router.put("/gastos/{gid}")
async def update_gasto(gid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    old = await db.gastos.find_one({"id": gid, "anulado": {"$ne": True}}, {"_id": 0})
    if not old:
        raise HTTPException(404, "No encontrado")
    g = await _payload(data)
    g["modificado"] = now_iso()
    cambios = [f"{k}: {old.get(k)} → {g[k]}" for k in ("total", "fecha", "tratamiento_iva", "tipo_iva", "deducible", "trabajo_id", "estado_pago", "ambito", "categoria") if old.get(k) != g.get(k)]
    await db.gastos.update_one({"id": gid}, {"$set": g})
    await audit(user, "modificacion", "gasto", gid, "; ".join(cambios)[:800])
    return await db.gastos.find_one({"id": gid}, {"_id": 0})


@router.post("/gastos/{gid}/anular")
async def anular_gasto(gid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    if not data.get("motivo"):
        raise HTTPException(400, "Indique el motivo")
    res = await db.gastos.update_one({"id": gid, "anulado": {"$ne": True}},
                                     {"$set": {"anulado": True, "anulacion": {"fecha": now_iso(), "usuario": user["username"], "motivo": data["motivo"]}}})
    if not res.matched_count:
        raise HTTPException(404, "No encontrado")
    await audit(user, "anulacion", "gasto", gid, data["motivo"])
    return {"ok": True}


@router.post("/gastos/{gid}/adjuntos")
async def upload_adjunto(gid: str, file: UploadFile = File(...), user: dict = Depends(can_write)):
    if not await db.gastos.find_one({"id": gid}):
        raise HTTPException(404, "No encontrado")
    content = await file.read()
    if len(content) > 12_000_000:
        raise HTTPException(400, "El archivo no puede superar 12 MB")
    aid = new_id()
    await db.archivos.insert_one({"id": aid, "tipo": "adjunto_gasto", "gasto_id": gid, "nombre": file.filename,
                                  "content_type": file.content_type or "application/octet-stream", "data": Binary(content), "creado": now_iso()})
    ref = {"id": aid, "nombre": file.filename, "tamano": len(content)}
    await db.gastos.update_one({"id": gid}, {"$push": {"adjuntos": ref}})
    await audit(user, "adjunto", "gasto", gid, file.filename)
    return ref


@router.get("/archivos/{aid}")
async def get_archivo(aid: str, user: dict = Depends(current_user)):
    a = await db.archivos.find_one({"id": aid})
    if not a:
        raise HTTPException(404, "No encontrado")
    return Response(bytes(a["data"]), media_type=a["content_type"], headers={"Content-Disposition": f'inline; filename="{a["nombre"]}"'})


# ---------------- Panel principal ----------------
async def _sum(coll, match, field):
    agg = await db[coll].aggregate([{"$match": match}, {"$group": {"_id": None, "s": {"$sum": f"${field}"}}}]).to_list(1)
    return r2(agg[0]["s"]) if agg else 0.0


@router.get("/dashboard")
async def dashboard(desde: str, hasta: str, user: dict = Depends(current_user)):
    rng = {"$gte": desde, "$lte": hasta}
    facturado = await _sum("facturas", {"estado": "emitida", "fecha": rng}, "base_imponible")
    facturado_total = await _sum("facturas", {"estado": "emitida", "fecha": rng}, "total")
    cobros = await _sum("cobros", {"anulado": False, "fecha": rng}, "importe")
    total_emit = await _sum("facturas", {"estado": "emitida", "total": {"$gt": 0}}, "total")
    ids = [f["id"] for f in await db.facturas.find({"estado": "emitida", "total": {"$gt": 0}}, {"id": 1}).to_list(50000)]
    cobrado_all = await _sum("cobros", {"anulado": False, "factura_id": {"$in": ids}}, "importe")
    vencidas = await db.facturas.find({"estado": "emitida", "total": {"$gt": 0}, "vencimiento": {"$lt": today()}}, {"id": 1, "total": 1}).to_list(50000)
    venc_total = 0.0
    for v in vencidas:
        venc_total += max(0, v["total"] - await _sum("cobros", {"anulado": False, "factura_id": v["id"]}, "importe"))
    g_expl = await _sum("gastos", {"anulado": {"$ne": True}, "ambito": "explotacion", "fecha": rng}, "coste")
    g_central = await _sum("gastos", {"anulado": {"$ne": True}, "ambito": "central", "fecha": rng}, "coste")
    g_pend = await _sum("gastos", {"anulado": {"$ne": True}, "estado_pago": "pendiente"}, "total")
    from routes_personal import personal_periodo
    pers = await personal_periodo(desde, hasta)
    personal = pers["explotacion"]
    g_central = r2(g_central + pers["central"])
    res_expl = r2(facturado - g_expl - personal)
    recientes = await db.facturas.find({"estado": {"$ne": "borrador"}}, {"_id": 0, "lineas": 0}).sort("emitida_en", -1).to_list(6)
    return {"facturado": facturado, "facturado_total": facturado_total, "cobros": cobros,
            "pendiente_cobro": r2(total_emit - cobrado_all), "vencido": r2(venc_total),
            "gastos_explotacion": g_expl, "gastos_central": g_central, "personal_central": pers["central"], "gastos_pendientes_pago": g_pend, "personal": personal,
            "resultado_explotacion": res_expl, "resultado": r2(res_expl - g_central),
            "borradores": await db.facturas.count_documents({"estado": "borrador"}),
            "presupuestos_abiertos": await db.presupuestos.count_documents({"estado": {"$in": ["en_preparacion", "presentado"]}}),
            "trabajos_en_curso": await db.trabajos.count_documents({"estado": {"$in": ["planificado", "en_curso"]}}),
            "recientes": recientes}


@router.get("/dashboard/evolucion")
async def evolucion(user: dict = Depends(current_user)):
    out = []
    from datetime import date
    d = today_date().replace(day=1)
    for i in range(11, -1, -1):
        m = (d.month - 1 - i) % 12 + 1
        y = d.year + (d.month - 1 - i) // 12
        pref = f"{y}-{m:02d}"
        rng = {"$gte": f"{pref}-01", "$lte": f"{pref}-31"}
        out.append({"mes": pref, "facturado": await _sum("facturas", {"estado": "emitida", "fecha": rng}, "base_imponible"),
                    "gastos": await _sum("gastos", {"anulado": {"$ne": True}, "fecha": rng}, "coste"),
                    "cobros": await _sum("cobros", {"anulado": False, "fecha": rng}, "importe")})
    return out
