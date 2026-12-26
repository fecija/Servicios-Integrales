from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Body
from core import db, new_id, now_iso, today, today_date, current_user, can_write, audit, next_number, calc_lineas, r2

router = APIRouter(prefix="/api")

PRES_ESTADOS = ("en_preparacion", "presentado", "aprobado", "rechazado", "anulado")
PRES_ESTADOS_LISTA = PRES_ESTADOS + ("facturado",)
TRAB_ESTADOS = ("planificado", "en_curso", "finalizado", "facturado", "cerrado", "anulado")
TRAB_ACTIVOS = ("planificado", "en_curso", "finalizado")
LINE_FIELDS = ("servicio_id", "codigo", "descripcion", "unidad", "cantidad", "precio", "descuento", "tipo_iva", "tratamiento_iva", "causa_exencion")


def norm_lineas(lineas):
    return [{k: ln.get(k) for k in LINE_FIELDS} for ln in (lineas or []) if (ln.get("descripcion") or "").strip()]


async def cliente_or_400(cid):
    c = await db.clientes.find_one({"id": cid}, {"_id": 0})
    if not c:
        raise HTTPException(400, "Cliente no válido")
    return c


async def check_lugar(lugar_id, cliente_id):
    if lugar_id and not await db.lugares.find_one({"id": lugar_id, "cliente_id": cliente_id}):
        raise HTTPException(400, "El lugar de trabajo no pertenece a ese cliente")


# ---------------- Presupuestos ----------------
@router.get("/presupuestos")
async def list_presupuestos(estado: str = "", cliente_id: str = "", user: dict = Depends(current_user)):
    f = {}
    if estado:
        f["estado"] = estado
    if cliente_id:
        f["cliente_id"] = cliente_id
    return await db.presupuestos.find(f, {"_id": 0, "lineas": 0}).sort("creado", -1).to_list(5000)


@router.get("/presupuestos/{pid}")
async def get_presupuesto(pid: str, user: dict = Depends(current_user)):
    p = await db.presupuestos.find_one({"id": pid}, {"_id": 0})
    if not p:
        raise HTTPException(404, "No encontrado")
    p["facturas"] = await db.facturas.find({"$or": _pres_fact_filter(p)}, {"_id": 0, "id": 1, "numero": 1, "estado": 1, "total": 1, "base_imponible": 1, "fecha": 1, "clase": 1}).to_list(100)
    p["importe_facturado"] = await facturado_presupuesto(p)
    return p


def _pres_fact_filter(p: dict) -> list:
    f = [{"presupuesto_id": p["id"]}]
    if p.get("trabajo_id"):
        f.append({"trabajo_id": p["trabajo_id"]})
    return f


async def facturado_presupuesto(p: dict) -> float:
    facts = await db.facturas.find({"estado": "emitida", "$or": _pres_fact_filter(p)}, {"_id": 0, "base_imponible": 1}).to_list(1000)
    return r2(sum(f["base_imponible"] for f in facts))


async def sync_estado_presupuesto(pid: str | None):
    p = await db.presupuestos.find_one({"id": pid}, {"_id": 0}) if pid else None
    if not p or p["estado"] not in ("aprobado", "facturado"):
        return
    fact = await facturado_presupuesto(p)
    completo = fact > 0 and fact >= r2(p.get("base_imponible")) - 0.01
    nuevo = "facturado" if completo and p["estado"] == "aprobado" else "aprobado" if not completo and p["estado"] == "facturado" else None
    if nuevo:
        hist = {"estado": nuevo, "fecha": now_iso(), "usuario": "sistema", "motivo": f"Facturado {fact:.2f} de {r2(p.get('base_imponible')):.2f}"}
        await db.presupuestos.update_one({"id": pid}, {"$set": {"estado": nuevo, "modificado": now_iso()}, "$push": {"historial": hist}})
        await audit({"id": "sistema", "username": "sistema"}, "cambio_estado", "presupuesto", pid, f"{p['numero']}: {p['estado']} → {nuevo}")


async def sync_documentos_factura(f: dict):
    await sync_estado_trabajo(f.get("trabajo_id"))
    pids = {f.get("presupuesto_id")}
    if f.get("trabajo_id"):
        t = await db.trabajos.find_one({"id": f["trabajo_id"]}, {"_id": 0, "presupuesto_id": 1})
        pids.add((t or {}).get("presupuesto_id"))
    for pid in pids - {None}:
        await sync_estado_presupuesto(pid)


async def _pres_payload(data: dict) -> dict:
    cli = await cliente_or_400(data.get("cliente_id"))
    await check_lugar(data.get("lugar_id"), cli["id"])
    calc = calc_lineas(norm_lineas(data.get("lineas")))
    return {"fecha": data.get("fecha") or today(), "validez_dias": int(data.get("validez_dias") or 30),
            "cliente_id": cli["id"], "cliente_nombre": cli["nombre"], "lugar_id": data.get("lugar_id") or None,
            "titulo": data.get("titulo", ""), "descripcion": data.get("descripcion", ""),
            "condiciones": data.get("condiciones", ""), "observaciones": data.get("observaciones", ""), **calc}


@router.post("/presupuestos")
async def create_presupuesto(data: dict = Body(...), user: dict = Depends(can_write)):
    payload = await _pres_payload(data)
    numero, serie = await next_number("presupuesto")
    doc = {"id": new_id(), "numero": numero, "serie": serie, "estado": "en_preparacion", "trabajo_id": None,
           "historial": [{"estado": "en_preparacion", "fecha": now_iso(), "usuario": user["username"]}],
           "creado": now_iso(), "modificado": now_iso(), **payload}
    await db.presupuestos.insert_one(dict(doc))
    await audit(user, "alta", "presupuesto", doc["id"], numero)
    return doc


@router.put("/presupuestos/{pid}")
async def update_presupuesto(pid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    p = await db.presupuestos.find_one({"id": pid})
    if not p:
        raise HTTPException(404, "No encontrado")
    if p["estado"] not in ("en_preparacion", "presentado"):
        raise HTTPException(400, "Solo se pueden modificar presupuestos en preparación o presentados")
    payload = await _pres_payload(data)
    await db.presupuestos.update_one({"id": pid}, {"$set": {**payload, "modificado": now_iso()}})
    await audit(user, "modificacion", "presupuesto", pid, p["numero"])
    return await db.presupuestos.find_one({"id": pid}, {"_id": 0})


@router.post("/presupuestos/{pid}/estado")
async def estado_presupuesto(pid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    estado = data.get("estado")
    if estado not in PRES_ESTADOS:
        raise HTTPException(400, "Estado no válido")
    p = await db.presupuestos.find_one({"id": pid})
    if not p:
        raise HTTPException(404, "No encontrado")
    if p.get("trabajo_id") or await db.facturas.count_documents({"presupuesto_id": pid, "estado": "emitida"}):
        raise HTTPException(400, "El presupuesto ya tiene trabajo o facturas asociadas; no se puede cambiar su estado")
    if estado == "aprobado" and not p.get("lineas"):
        raise HTTPException(400, "El presupuesto no tiene líneas")
    hist = {"estado": estado, "fecha": now_iso(), "usuario": user["username"], "motivo": data.get("motivo", "")}
    await db.presupuestos.update_one({"id": pid}, {"$set": {"estado": estado, "modificado": now_iso()}, "$push": {"historial": hist}})
    await audit(user, "cambio_estado", "presupuesto", pid, f"{p['numero']}: {p['estado']} → {estado}")
    return await db.presupuestos.find_one({"id": pid}, {"_id": 0})


@router.post("/presupuestos/{pid}/convertir-trabajo")
async def pres_to_trabajo(pid: str, user: dict = Depends(can_write)):
    p = await db.presupuestos.find_one({"id": pid}, {"_id": 0})
    if not p or p["estado"] not in ("aprobado", "facturado"):
        raise HTTPException(400, "Solo un presupuesto aprobado puede convertirse en trabajo")
    if p.get("trabajo_id"):
        raise HTTPException(400, "Este presupuesto ya tiene un trabajo")
    t = await _new_trabajo({"cliente_id": p["cliente_id"], "lugar_id": p.get("lugar_id"), "titulo": p["titulo"],
                            "descripcion": p["descripcion"], "importe_presupuestado": p["base_imponible"],
                            "presupuesto_id": pid, "presupuesto_numero": p["numero"], "tipo": "puntual"}, user)
    await db.presupuestos.update_one({"id": pid}, {"$set": {"trabajo_id": t["id"]}})
    await db.facturas.update_many({"presupuesto_id": pid, "trabajo_id": None}, {"$set": {"trabajo_id": t["id"]}})
    await sync_estado_trabajo(t["id"])
    return await db.trabajos.find_one({"id": t["id"]}, {"_id": 0})


@router.post("/presupuestos/{pid}/convertir-factura")
async def pres_to_factura(pid: str, data: dict = Body(default={}), user: dict = Depends(can_write)):
    p = await db.presupuestos.find_one({"id": pid}, {"_id": 0})
    if p and p["estado"] == "facturado":
        raise HTTPException(400, "Este presupuesto ya está facturado por completo. Consulte sus facturas en la ficha del presupuesto.")
    if not p or p["estado"] != "aprobado":
        raise HTTPException(400, "Solo un presupuesto aprobado puede facturarse")
    borr = await db.facturas.find_one({"estado": "borrador", "clase": {"$in": ["trabajo", "ordinaria", "parcial"]}, "base_imponible": {"$ne": 0},
                                       "$or": _pres_fact_filter(p)}, {"_id": 0, "id": 1, "creado": 1})
    if borr:
        raise HTTPException(400, f"Ya existe un borrador de factura de este presupuesto (creado el {borr['creado'][8:10]}/{borr['creado'][5:7]}/{borr['creado'][:4]}). Revíselo y emítalo desde Facturación → Borradores en lugar de crear otro.")
    fact = await facturado_presupuesto(p)
    if fact > 0 and not data.get("confirmar"):
        raise HTTPException(409, f"Este presupuesto ya tiene facturados {fact:.2f} € de {p['base_imponible']:.2f} € (base). ¿Crear otra factura con todas sus líneas?")
    from routes_facturas import crear_borrador
    return await crear_borrador({"clase": "trabajo", "cliente_id": p["cliente_id"], "lugar_id": p.get("lugar_id"),
                                 "presupuesto_id": pid, "trabajo_id": p.get("trabajo_id"), "lineas": p["lineas"],
                                 "observaciones": f"Según presupuesto {p['numero']}"}, user)


# ---------------- Trabajos ----------------
TRAB_FIELDS = ("cliente_id", "lugar_id", "titulo", "descripcion", "fecha_inicio", "fecha_fin", "importe_presupuestado",
               "estado", "tipo", "responsable", "observaciones")


async def _new_trabajo(data: dict, user: dict) -> dict:
    cli = await cliente_or_400(data.get("cliente_id"))
    await check_lugar(data.get("lugar_id"), cli["id"])
    ref, serie = await next_number("trabajo")
    doc = {"id": new_id(), "referencia": ref, "cliente_id": cli["id"], "cliente_nombre": cli["nombre"],
           "lugar_id": data.get("lugar_id") or None, "titulo": data.get("titulo", ""), "descripcion": data.get("descripcion", ""),
           "fecha_inicio": data.get("fecha_inicio") or today(), "fecha_fin": data.get("fecha_fin") or None,
           "importe_presupuestado": r2(data.get("importe_presupuestado")), "estado": data.get("estado") or "en_curso",
           "tipo": data.get("tipo") or "puntual", "responsable": data.get("responsable", ""), "observaciones": data.get("observaciones", ""),
           "presupuesto_id": data.get("presupuesto_id"), "presupuesto_numero": data.get("presupuesto_numero"),
           "creado": now_iso(), "modificado": now_iso()}
    await db.trabajos.insert_one(dict(doc))
    await audit(user, "alta", "trabajo", doc["id"], ref)
    return doc


@router.get("/trabajos")
async def list_trabajos(estado: str = "", cliente_id: str = "", lugar_id: str = "", user: dict = Depends(current_user)):
    f = {k: v for k, v in (("estado", estado), ("cliente_id", cliente_id), ("lugar_id", lugar_id)) if v and v != "todos"}
    if estado == "activos":
        f["estado"] = {"$in": list(TRAB_ACTIVOS)}
    from routes_personal import ensure_open_months
    await ensure_open_months()
    items = await db.trabajos.find(f, {"_id": 0}).sort("creado", -1).to_list(5000)
    for t in items:
        t["economia"] = await economia_trabajo(t)
    return items


@router.post("/trabajos")
async def create_trabajo(data: dict = Body(...), user: dict = Depends(can_write)):
    return await _new_trabajo(data, user)


@router.get("/trabajos/{tid}")
async def get_trabajo(tid: str, user: dict = Depends(current_user)):
    t = await db.trabajos.find_one({"id": tid}, {"_id": 0})
    if not t:
        raise HTTPException(404, "No encontrado")
    from routes_personal import ensure_open_months
    await ensure_open_months()
    t["economia"] = await economia_trabajo(t)
    t["facturas"] = await db.facturas.find({"trabajo_id": tid}, {"_id": 0, "lineas": 0}).sort("creado", -1).to_list(500)
    t["gastos"] = await db.gastos.find({"trabajo_id": tid, "anulado": {"$ne": True}}, {"_id": 0}).sort("fecha", -1).to_list(2000)
    return t


@router.put("/trabajos/{tid}")
async def update_trabajo(tid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    t = await db.trabajos.find_one({"id": tid})
    if not t:
        raise HTTPException(404, "No encontrado")
    upd = {k: data[k] for k in TRAB_FIELDS if k in data}
    if upd.get("estado") and upd["estado"] not in TRAB_ESTADOS:
        raise HTTPException(400, "Estado no válido")
    if "cliente_id" in upd and upd["cliente_id"] != t["cliente_id"]:
        if await db.facturas.count_documents({"trabajo_id": tid, "estado": "emitida"}):
            raise HTTPException(400, "No se puede cambiar el cliente de un trabajo con facturas emitidas")
        upd["cliente_nombre"] = (await cliente_or_400(upd["cliente_id"]))["nombre"]
    await check_lugar(upd.get("lugar_id", t.get("lugar_id")), upd.get("cliente_id", t["cliente_id"]))
    if "importe_presupuestado" in upd:
        upd["importe_presupuestado"] = r2(upd["importe_presupuestado"])
    upd["modificado"] = now_iso()
    await db.trabajos.update_one({"id": tid}, {"$set": upd})
    await audit(user, "modificacion", "trabajo", tid, t["referencia"])
    if "importe_presupuestado" in upd and upd.get("estado", t["estado"]) == t["estado"]:
        await sync_estado_trabajo(tid)
    return await db.trabajos.find_one({"id": tid}, {"_id": 0})


async def sync_estado_trabajo(tid: str | None, revertir: bool = True):
    t = await db.trabajos.find_one({"id": tid}, {"_id": 0}) if tid else None
    if not t or t["estado"] not in TRAB_ACTIVOS + ("facturado",):
        return
    e = await economia_trabajo(t)
    if e["presupuestado"] > 0:
        completo = e["facturado"] >= e["presupuestado"] - 0.01
    else:
        completo = e["facturado"] > 0 and await db.facturas.count_documents({"trabajo_id": tid, "estado": "emitida", "clase": {"$nin": ["parcial", "rectificativa"]}}) > 0
    nuevo = "facturado" if completo and t["estado"] in TRAB_ACTIVOS else "finalizado" if revertir and not completo and t["estado"] == "facturado" else None
    if nuevo:
        await db.trabajos.update_one({"id": tid}, {"$set": {"estado": nuevo, "modificado": now_iso()}})
        await audit({"id": "sistema", "username": "sistema"}, "cambio_estado", "trabajo", tid, f"{t['referencia']}: {t['estado']} → {nuevo} (facturado {e['facturado']} de {e['presupuestado']})")


async def sync_trabajos_activos():
    for t in await db.trabajos.find({"estado": {"$in": list(TRAB_ACTIVOS)}}, {"_id": 0, "id": 1}).to_list(10000):
        await sync_estado_trabajo(t["id"], revertir=False)
    for p in await db.presupuestos.find({"estado": "aprobado"}, {"_id": 0, "id": 1}).to_list(10000):
        await sync_estado_presupuesto(p["id"])


async def economia_trabajo(t: dict) -> dict:
    facts = await db.facturas.find({"trabajo_id": t["id"], "estado": "emitida"}, {"_id": 0, "id": 1, "base_imponible": 1, "total": 1}).to_list(1000)
    ids = [f["id"] for f in facts]
    cobrado = 0.0
    if ids:
        agg = await db.cobros.aggregate([{"$match": {"factura_id": {"$in": ids}, "anulado": {"$ne": True}}},
                                         {"$group": {"_id": None, "s": {"$sum": "$importe"}}}]).to_list(1)
        cobrado = agg[0]["s"] if agg else 0.0
    q = {"$or": [{"trabajo_id": t["id"]}] + ([{"presupuesto_id": t["presupuesto_id"], "trabajo_id": None}] if t.get("presupuesto_id") else []), "anulado": {"$ne": True}}
    gagg = await db.gastos.aggregate([{"$match": q}, {"$group": {"_id": None, "s": {"$sum": "$coste"}, "pend": {"$sum": {"$cond": [{"$eq": ["$estado_pago", "pendiente"]}, "$total", 0]}}}}]).to_list(1)
    gastos = gagg[0]["s"] if gagg else 0.0
    from routes_personal import personal_imputado
    personal = await personal_imputado("trabajo", t["id"])
    facturado = r2(sum(f["base_imponible"] for f in facts))
    facturado_total = r2(sum(f["total"] for f in facts))
    resultado = r2(facturado - gastos - personal)
    return {"presupuestado": r2(t.get("importe_presupuestado")), "facturado": facturado, "facturado_total": facturado_total,
            "cobrado": r2(cobrado), "pendiente_cobro": r2(facturado_total - cobrado), "gastos_directos": r2(gastos),
            "gastos_pendientes_pago": r2(gagg[0]["pend"] if gagg else 0), "personal": personal, "resultado": resultado,
            "margen": r2(resultado / facturado * 100) if facturado else None,
            "pendiente_facturar": r2(max(0, (t.get("importe_presupuestado") or 0) - facturado))}


# ---------------- Contratos ----------------
CONT_FIELDS = ("cliente_id", "lugar_id", "servicio_id", "concepto", "precio", "tipo_iva", "tratamiento_iva", "causa_exencion",
               "periodicidad", "fecha_inicio", "fecha_fin", "condiciones", "estado", "dias_vencimiento")
PERIODOS = {"mensual": 1, "bimestral": 2, "trimestral": 3, "semestral": 6, "anual": 12}


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


async def _contrato_payload(data: dict) -> dict:
    cli = await cliente_or_400(data.get("cliente_id"))
    await check_lugar(data.get("lugar_id"), cli["id"])
    if data.get("periodicidad") not in PERIODOS:
        raise HTTPException(400, "Periodicidad no válida")
    if not data.get("concepto") or not data.get("fecha_inicio"):
        raise HTTPException(400, "Concepto y fecha de inicio son obligatorios")
    out = {k: data.get(k) for k in CONT_FIELDS}
    out.update({"cliente_nombre": cli["nombre"], "precio": r2(data.get("precio")), "lugar_id": data.get("lugar_id") or None,
                "estado": data.get("estado") or "activo", "tratamiento_iva": data.get("tratamiento_iva") or "sujeto",
                "tipo_iva": float(data.get("tipo_iva") if data.get("tipo_iva") is not None else 21)})
    return out


@router.get("/contratos")
async def list_contratos(cliente_id: str = "", user: dict = Depends(current_user)):
    f = {"cliente_id": cliente_id} if cliente_id else {}
    return await db.contratos.find(f, {"_id": 0}).sort("creado", -1).to_list(5000)


@router.post("/contratos")
async def create_contrato(data: dict = Body(...), user: dict = Depends(can_write)):
    payload = await _contrato_payload(data)
    ref, _ = await next_number("contrato")
    doc = {"id": new_id(), "referencia": ref, "creado": now_iso(), "modificado": now_iso(), **payload}
    await db.contratos.insert_one(dict(doc))
    await audit(user, "alta", "contrato", doc["id"], ref)
    return doc


@router.put("/contratos/{cid}")
async def update_contrato(cid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    c = await db.contratos.find_one({"id": cid})
    if not c:
        raise HTTPException(404, "No encontrado")
    payload = await _contrato_payload(data)
    await db.contratos.update_one({"id": cid}, {"$set": {**payload, "modificado": now_iso()}})
    await audit(user, "modificacion", "contrato", cid, c["referencia"])
    return await db.contratos.find_one({"id": cid}, {"_id": 0})


@router.delete("/contratos/{cid}")
async def delete_contrato(cid: str, user: dict = Depends(can_write)):
    if await db.facturas.count_documents({"contrato_id": cid}):
        raise HTTPException(400, "El contrato tiene facturas. Márquelo como finalizado en lugar de eliminarlo.")
    await db.contratos.delete_one({"id": cid})
    await audit(user, "baja", "contrato", cid)
    return {"ok": True}


def periodos_contrato(c: dict, hasta: date) -> list[str]:
    ini = date.fromisoformat(c["fecha_inicio"][:10]).replace(day=1)
    fin = date.fromisoformat(c["fecha_fin"][:10]) if c.get("fecha_fin") else None
    step, out, d = PERIODOS[c["periodicidad"]], [], ini
    while d <= hasta and (not fin or d <= fin):
        out.append(d.strftime("%Y-%m"))
        d = add_months(d, step)
    return out


@router.get("/contratos-propuestas")
async def propuestas(user: dict = Depends(current_user)):
    out = []
    for c in await db.contratos.find({"estado": "activo"}, {"_id": 0}).to_list(5000):
        usados = {f["periodo"] for f in await db.facturas.find({"contrato_id": c["id"], "estado": {"$ne": "anulada"}}, {"periodo": 1}).to_list(5000) if f.get("periodo")}
        for p in periodos_contrato(c, today_date()):
            if p not in usados:
                out.append({"contrato_id": c["id"], "referencia": c["referencia"], "cliente_nombre": c["cliente_nombre"],
                            "concepto": c["concepto"], "periodo": p, "precio": c["precio"], "periodicidad": c["periodicidad"]})
    return sorted(out, key=lambda x: (x["periodo"], x["referencia"]))


@router.post("/contratos/{cid}/generar-borrador")
async def generar_borrador(cid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    c = await db.contratos.find_one({"id": cid}, {"_id": 0})
    periodo = data.get("periodo")
    if not c or periodo not in periodos_contrato(c, today_date()):
        raise HTTPException(400, "Periodo no válido para este contrato")
    if await db.facturas.find_one({"contrato_id": cid, "periodo": periodo, "estado": {"$ne": "anulada"}}):
        raise HTTPException(400, "Ese periodo ya tiene factura o borrador")
    y, m = map(int, periodo.split("-"))
    meses = PERIODOS[c["periodicidad"]]
    last = add_months(date(y, m, 1), meses - 1)
    etiqueta = f"{m:02d}/{y}" if meses == 1 else f"{m:02d}/{y} a {last.month:02d}/{last.year}"
    from routes_facturas import crear_borrador
    return await crear_borrador({"clase": "periodica", "cliente_id": c["cliente_id"], "lugar_id": c.get("lugar_id"),
                                 "contrato_id": cid, "periodo": periodo, "dias_vencimiento": c.get("dias_vencimiento"),
                                 "fecha_operacion": f"{periodo}-01",
                                 "lineas": [{"servicio_id": c.get("servicio_id"), "descripcion": f"{c['concepto']} — periodo {etiqueta}",
                                             "unidad": "servicio", "cantidad": 1, "precio": c["precio"], "descuento": 0,
                                             "tipo_iva": c["tipo_iva"], "tratamiento_iva": c["tratamiento_iva"],
                                             "causa_exencion": c.get("causa_exencion")}],
                                 "observaciones": f"Contrato {c['referencia']}"}, user)
