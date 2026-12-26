from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, Body
from fastapi.responses import Response
from bson import Binary
from core import db, new_id, now_iso, today, today_date, current_user, can_write, is_admin, audit, next_number, calc_lineas, r2
from routes_docs import norm_lineas, cliente_or_400, check_lugar
from verifactu import crear_registro, qr_url, log_evento, verificar_cadena
from pdf import build_pdf

router = APIRouter(prefix="/api")
CLASES = ("ordinaria", "trabajo", "periodica", "parcial", "rectificativa")
SNAP_CLI = ("nombre", "nif", "direccion", "cp", "poblacion", "provincia", "pais", "email", "tipo")


async def _snapshots(data: dict) -> dict:
    cli = await cliente_or_400(data.get("cliente_id"))
    await check_lugar(data.get("lugar_id"), cli["id"])
    lug = await db.lugares.find_one({"id": data["lugar_id"]}, {"_id": 0}) if data.get("lugar_id") else None
    return {"cliente_snapshot": {k: cli.get(k) for k in SNAP_CLI},
            "lugar_snapshot": {k: lug.get(k) for k in ("nombre", "direccion", "cp", "poblacion")} if lug else None}


async def crear_borrador(data: dict, user: dict) -> dict:
    snaps = await _snapshots(data)
    calc = calc_lineas(norm_lineas(data.get("lineas")))
    doc = {"id": new_id(), "numero": None, "serie": None, "estado": "borrador", "clase": data.get("clase") or "ordinaria",
           "tipo_factura": data.get("tipo_factura") or "F1", "tipo_rectificativa": data.get("tipo_rectificativa"),
           "factura_rectificada_id": data.get("factura_rectificada_id"), "factura_rectificada_numero": data.get("factura_rectificada_numero"),
           "factura_rectificada_fecha": data.get("factura_rectificada_fecha"), "importe_rectificado": data.get("importe_rectificado"),
           "motivo_rectificacion": data.get("motivo_rectificacion"),
           "cliente_id": data["cliente_id"], "lugar_id": data.get("lugar_id") or None, "trabajo_id": data.get("trabajo_id") or None,
           "presupuesto_id": data.get("presupuesto_id") or None, "contrato_id": data.get("contrato_id") or None,
           "periodo": data.get("periodo"), "fecha": None, "fecha_operacion": data.get("fecha_operacion") or None,
           "dias_vencimiento": data.get("dias_vencimiento"), "vencimiento": None, "forma_pago": data.get("forma_pago", "Transferencia bancaria"),
           "observaciones": data.get("observaciones", ""), "rectificada_por": [], "creado": now_iso(), "modificado": now_iso(),
           **snaps, **calc}
    await db.facturas.insert_one(dict(doc))
    await audit(user, "alta_borrador", "factura", doc["id"], f"{doc['clase']} {snaps['cliente_snapshot']['nombre']}")
    return doc


async def cobrado_de(fid: str) -> float:
    agg = await db.cobros.aggregate([{"$match": {"factura_id": fid, "anulado": {"$ne": True}}},
                                     {"$group": {"_id": None, "s": {"$sum": "$importe"}}}]).to_list(1)
    return r2(agg[0]["s"]) if agg else 0.0


def estado_cobro(f: dict, cobrado: float) -> str:
    if f["estado"] != "emitida":
        return "-"
    if f["total"] <= 0:
        return "abono"
    pend = r2(f["total"] - cobrado)
    if pend <= 0:
        return "cobrada"
    if f.get("vencimiento") and f["vencimiento"] < today():
        return "vencida"
    return "parcial" if cobrado > 0 else "pendiente"


async def enrich(f: dict) -> dict:
    c = await cobrado_de(f["id"]) if f["estado"] == "emitida" else 0.0
    f["cobrado"] = c
    f["pendiente"] = r2(max(0, f["total"] - c)) if f["estado"] == "emitida" else 0.0
    f["estado_cobro"] = estado_cobro(f, c)
    return f


@router.get("/facturas")
async def list_facturas(estado: str = "", cliente_id: str = "", trabajo_id: str = "", contrato_id: str = "", lugar_id: str = "",
                        desde: str = "", hasta: str = "", estado_cobro: str = "", user: dict = Depends(current_user)):
    f = {k: v for k, v in (("estado", estado), ("cliente_id", cliente_id), ("trabajo_id", trabajo_id),
                           ("contrato_id", contrato_id), ("lugar_id", lugar_id)) if v}
    if desde or hasta:
        f["fecha"] = {k: v for k, v in (("$gte", desde), ("$lte", hasta)) if v}
    items = await db.facturas.find(f, {"_id": 0, "lineas": 0}).sort([("fecha", -1), ("creado", -1)]).to_list(10000)
    items = [await enrich(x) for x in items]
    if estado_cobro:
        items = [x for x in items if x["estado_cobro"] in estado_cobro.split(",")]
    return items


@router.get("/facturas/{fid}")
async def get_factura(fid: str, user: dict = Depends(current_user)):
    f = await db.facturas.find_one({"id": fid}, {"_id": 0})
    if not f:
        raise HTTPException(404, "No encontrada")
    await enrich(f)
    f["cobros"] = await db.cobros.find({"factura_id": fid}, {"_id": 0}).sort("fecha", 1).to_list(500)
    f["registros"] = await db.registros_facturacion.find({"factura_id": fid}, {"_id": 0}).sort("secuencia", 1).to_list(10)
    return f


@router.post("/facturas")
async def create_factura(data: dict = Body(...), user: dict = Depends(can_write)):
    if data.get("clase") == "rectificativa":
        raise HTTPException(400, "Las rectificativas se crean desde la factura original")
    return await crear_borrador(data, user)


@router.put("/facturas/{fid}")
async def update_factura(fid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    f = await db.facturas.find_one({"id": fid})
    if not f:
        raise HTTPException(404, "No encontrada")
    if f["estado"] != "borrador":
        raise HTTPException(400, "Una factura emitida no puede modificarse. Use una factura rectificativa.")
    upd = {**await _snapshots({**f, **{k: data[k] for k in ("cliente_id", "lugar_id") if k in data}}),
           **calc_lineas(norm_lineas(data.get("lineas", f["lineas"])))}
    for k in ("cliente_id", "lugar_id", "trabajo_id", "fecha_operacion", "dias_vencimiento", "forma_pago", "observaciones",
              "clase", "motivo_rectificacion", "vencimiento_manual"):
        if k in data:
            upd[k] = data[k] or None if k in ("lugar_id", "trabajo_id", "fecha_operacion") else data[k]
    if f["clase"] == "rectificativa":
        upd["clase"] = "rectificativa"
    elif upd.get("clase") not in CLASES[:4]:
        upd["clase"] = f["clase"]
    upd["modificado"] = now_iso()
    await db.facturas.update_one({"id": fid}, {"$set": upd})
    await audit(user, "modificacion_borrador", "factura", fid)
    return await db.facturas.find_one({"id": fid}, {"_id": 0})


@router.delete("/facturas/{fid}")
async def delete_borrador(fid: str, user: dict = Depends(can_write)):
    f = await db.facturas.find_one({"id": fid})
    if not f or f["estado"] != "borrador":
        raise HTTPException(400, "Solo se pueden eliminar borradores. Las facturas emitidas se anulan o rectifican.")
    await db.facturas.delete_one({"id": fid, "estado": "borrador"})
    await audit(user, "eliminacion_borrador", "factura", fid)
    return {"ok": True}


async def _empresa_valida() -> dict:
    emp = await db.empresa.find_one({"id": "empresa"}, {"_id": 0})
    if not emp or not emp.get("nif") or not emp.get("nombre"):
        raise HTTPException(400, "Complete el nombre y NIF de la empresa en Configuración antes de emitir")
    return emp


async def _logo():
    f = await db.archivos.find_one({"id": "logo"})
    return bytes(f["data"]) if f else None


@router.post("/facturas/{fid}/emitir")
async def emitir(fid: str, data: dict = Body(default={}), user: dict = Depends(can_write)):
    f = await db.facturas.find_one({"id": fid}, {"_id": 0})
    if not f or f["estado"] != "borrador":
        raise HTTPException(400, "Solo se pueden emitir borradores")
    emp = await _empresa_valida()
    cli = await cliente_or_400(f["cliente_id"])
    if not cli.get("nif"):
        raise HTTPException(400, "El cliente no tiene NIF/CIF. Es obligatorio en una factura completa.")
    if not cli.get("direccion"):
        raise HTTPException(400, "El cliente no tiene domicilio. Es obligatorio en una factura completa.")
    if not f["lineas"]:
        raise HTTPException(400, "La factura no tiene líneas")
    for ln in f["lineas"]:
        if ln["tratamiento_iva"] in ("exento",) and not ln.get("causa_exencion"):
            raise HTTPException(400, f"Indique la causa de exención en la línea «{ln['descripcion']}»")
    es_rect = f["clase"] == "rectificativa"
    if not es_rect and f["total"] <= 0:
        raise HTTPException(400, "El total debe ser positivo. Para abonos use una factura rectificativa.")
    if f.get("contrato_id") and f.get("periodo") and await db.facturas.find_one(
            {"contrato_id": f["contrato_id"], "periodo": f["periodo"], "estado": "emitida"}):
        raise HTTPException(400, "Ese periodo del contrato ya está facturado")
    snaps = await _snapshots(f)
    numero, serie = await next_number("rectificativa" if es_rect else "factura", data.get("serie"))
    hoy = today()
    dias = f.get("dias_vencimiento") if f.get("dias_vencimiento") not in (None, "") else emp.get("dias_vencimiento", 30)
    upd = {**snaps, "numero": numero, "serie": serie, "fecha": hoy, "estado": "emitida",
           "fecha_operacion": f.get("fecha_operacion") or hoy,
           "vencimiento": f.get("vencimiento_manual") or (today_date() + timedelta(days=int(dias))).isoformat(),
           "empresa_snapshot": {k: emp.get(k) for k in ("nombre", "nif", "domicilio_fiscal", "direccion", "cp", "poblacion", "provincia",
                                                        "telefono", "email", "iban", "texto_pie_factura", "registro_mercantil")},
           "emitida_por": user["username"], "emitida_en": now_iso()}
    full = {**f, **upd}
    reg = await crear_registro("alta", full, emp, user)
    full.update({"registro_id": reg["id"], "huella": reg["Huella"], "qr_url": qr_url(emp["nif"], numero, hoy, f["total"])})
    pdf = build_pdf(full, upd["empresa_snapshot"], "factura", await _logo())
    pdf_id = new_id()
    await db.archivos.insert_one({"id": pdf_id, "tipo": "factura_pdf", "factura_id": fid, "nombre": f"{numero}.pdf",
                                  "content_type": "application/pdf", "data": Binary(pdf), "creado": now_iso()})
    await db.facturas.update_one({"id": fid, "estado": "borrador"}, {"$set": {**upd, "registro_id": reg["id"], "huella": reg["Huella"],
                                                                            "qr_url": full["qr_url"], "pdf_id": pdf_id}})
    if es_rect and f.get("factura_rectificada_id"):
        await db.facturas.update_one({"id": f["factura_rectificada_id"]}, {"$push": {"rectificada_por": {"id": fid, "numero": numero}}})
    await audit(user, "emision", "factura", fid, f"{numero} total {f['total']}")
    from routes_docs import sync_estado_trabajo
    await sync_estado_trabajo(f.get("trabajo_id"))
    return await get_factura(fid, user)


@router.post("/facturas/{fid}/rectificar")
async def rectificar(fid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    f = await db.facturas.find_one({"id": fid}, {"_id": 0})
    if not f or f["estado"] != "emitida" or f["clase"] == "rectificativa" and data.get("modo") == "S":
        raise HTTPException(400, "Solo se pueden rectificar facturas emitidas")
    tipo, modo = data.get("tipo_rectificativa", "R1"), data.get("modo", "I")
    if tipo not in ("R1", "R2", "R3", "R4") or modo not in ("I", "S"):
        raise HTTPException(400, "Tipo de rectificativa no válido")
    if not data.get("motivo"):
        raise HTTPException(400, "Indique el motivo de la rectificación")
    lineas = [dict(ln) for ln in f["lineas"]]
    if modo == "I":
        for ln in lineas:
            ln["cantidad"] = -ln["cantidad"]
    return await crear_borrador({"clase": "rectificativa", "tipo_factura": tipo, "tipo_rectificativa": modo,
                                 "factura_rectificada_id": fid, "factura_rectificada_numero": f["numero"],
                                 "factura_rectificada_fecha": f["fecha"], "motivo_rectificacion": data["motivo"],
                                 "importe_rectificado": {"base": f["base_imponible"], "cuota": f["cuota_iva"]} if modo == "S" else None,
                                 "cliente_id": f["cliente_id"], "lugar_id": f.get("lugar_id"), "trabajo_id": f.get("trabajo_id"),
                                 "presupuesto_id": f.get("presupuesto_id"), "contrato_id": f.get("contrato_id"), "lineas": lineas,
                                 "fecha_operacion": f.get("fecha_operacion")}, user)


@router.post("/facturas/{fid}/anular")
async def anular(fid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    f = await db.facturas.find_one({"id": fid}, {"_id": 0})
    if not f or f["estado"] != "emitida":
        raise HTTPException(400, "Solo se pueden anular facturas emitidas")
    if not data.get("motivo"):
        raise HTTPException(400, "Indique el motivo de la anulación")
    if await cobrado_de(fid) > 0:
        raise HTTPException(400, "La factura tiene cobros registrados. Anule primero los cobros o emita una rectificativa.")
    emp = await _empresa_valida()
    reg = await crear_registro("anulacion", f, emp, user)
    await db.facturas.update_one({"id": fid}, {"$set": {"estado": "anulada", "anulacion": {"fecha": now_iso(), "motivo": data["motivo"],
                                                                                          "usuario": user["username"], "registro_id": reg["id"]}}})
    await audit(user, "anulacion", "factura", fid, f"{f['numero']}: {data['motivo']}")
    from routes_docs import sync_estado_trabajo
    await sync_estado_trabajo(f.get("trabajo_id"))
    return await get_factura(fid, user)


@router.get("/facturas/{fid}/pdf")
async def factura_pdf(fid: str, user: dict = Depends(current_user)):
    f = await db.facturas.find_one({"id": fid}, {"_id": 0})
    if not f:
        raise HTTPException(404, "No encontrada")
    if f.get("pdf_id"):
        a = await db.archivos.find_one({"id": f["pdf_id"]})
        pdf = bytes(a["data"])
    else:
        emp = await db.empresa.find_one({"id": "empresa"}, {"_id": 0})
        pdf = build_pdf(f, emp, "factura", await _logo(), borrador=True)
    name = f.get("numero") or "borrador"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}.pdf"'})


@router.get("/presupuestos/{pid}/pdf")
async def presupuesto_pdf(pid: str, user: dict = Depends(current_user)):
    p = await db.presupuestos.find_one({"id": pid}, {"_id": 0})
    if not p:
        raise HTTPException(404, "No encontrado")
    p["cliente_snapshot"] = await db.clientes.find_one({"id": p["cliente_id"]}, {"_id": 0})
    if p.get("lugar_id"):
        p["lugar_snapshot"] = await db.lugares.find_one({"id": p["lugar_id"]}, {"_id": 0})
    emp = await db.empresa.find_one({"id": "empresa"}, {"_id": 0})
    pdf = build_pdf(p, emp, "presupuesto", await _logo())
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{p["numero"]}.pdf"'})


# ---------------- Registro VERI*FACTU ----------------
@router.get("/sif/registros")
async def sif_registros(user: dict = Depends(current_user)):
    return await db.registros_facturacion.find({}, {"_id": 0}).sort("secuencia", -1).to_list(5000)


@router.get("/sif/eventos")
async def sif_eventos(user: dict = Depends(is_admin)):
    return await db.eventos_sif.find({}, {"_id": 0}).sort("secuencia", -1).to_list(5000)


@router.post("/sif/verificar")
async def sif_verificar(user: dict = Depends(current_user)):
    res = await verificar_cadena()
    await log_evento("verificacion_integridad" if res["integra"] else "anomalia_integridad",
                     "Cadena íntegra" if res["integra"] else "; ".join(res["errores"])[:500], user)
    return res


@router.get("/sif/exportar")
async def sif_exportar(user: dict = Depends(is_admin)):
    regs = await db.registros_facturacion.find({}, {"_id": 0}).sort("secuencia", 1).to_list(None)
    await log_evento("exportacion_registros", f"{len(regs)} registros exportados", user)
    return {"generado": now_iso(), "registros": regs}


# ---------------- Cobros ----------------
FORMAS = ("transferencia", "efectivo", "tarjeta", "cheque", "domiciliacion", "otro")


@router.post("/facturas/{fid}/cobros")
async def add_cobro(fid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    f = await db.facturas.find_one({"id": fid}, {"_id": 0})
    if not f or f["estado"] != "emitida":
        raise HTTPException(400, "Solo se pueden registrar cobros de facturas emitidas")
    importe = r2(data.get("importe"))
    if importe <= 0:
        raise HTTPException(400, "El importe debe ser mayor que cero")
    if data.get("forma") not in FORMAS:
        raise HTTPException(400, "Forma de cobro no válida")
    pendiente = r2(f["total"] - await cobrado_de(fid))
    exceso = r2(importe - pendiente) if importe > pendiente else 0.0
    if exceso > 0 and not data.get("confirmar_exceso"):
        raise HTTPException(409, f"El cobro supera el importe pendiente ({pendiente:.2f} €). Confirme para registrar {exceso:.2f} € como saldo a favor del cliente.")
    c = {"id": new_id(), "factura_id": fid, "factura_numero": f["numero"], "cliente_id": f["cliente_id"],
         "cliente_nombre": f["cliente_snapshot"]["nombre"], "fecha": data.get("fecha") or today(), "importe": importe,
         "exceso": exceso, "forma": data["forma"], "referencia": data.get("referencia", ""), "observaciones": data.get("observaciones", ""),
         "anulado": False, "usuario": user["username"], "creado": now_iso()}
    await db.cobros.insert_one(dict(c))
    await audit(user, "alta", "cobro", c["id"], f"{f['numero']} {importe} {'(exceso ' + str(exceso) + ')' if exceso else ''}")
    return c


@router.post("/cobros/{cid}/anular")
async def anular_cobro(cid: str, data: dict = Body(...), user: dict = Depends(can_write)):
    c = await db.cobros.find_one({"id": cid, "anulado": False})
    if not c:
        raise HTTPException(404, "Cobro no encontrado")
    if not data.get("motivo"):
        raise HTTPException(400, "Indique el motivo")
    await db.cobros.update_one({"id": cid}, {"$set": {"anulado": True, "anulacion": {"fecha": now_iso(), "usuario": user["username"], "motivo": data["motivo"]}}})
    await audit(user, "anulacion", "cobro", cid, f"{c['factura_numero']} {c['importe']}: {data['motivo']}")
    return {"ok": True}


@router.get("/cobros")
async def list_cobros(desde: str = "", hasta: str = "", cliente_id: str = "", user: dict = Depends(current_user)):
    f = {"anulado": False}
    if cliente_id:
        f["cliente_id"] = cliente_id
    if desde or hasta:
        f["fecha"] = {k: v for k, v in (("$gte", desde), ("$lte", hasta)) if v}
    return await db.cobros.find(f, {"_id": 0}).sort("fecha", -1).to_list(10000)


@router.get("/cobros/saldos")
async def saldos(user: dict = Depends(current_user)):
    facts = [await enrich(x) for x in await db.facturas.find({"estado": "emitida"}, {"_id": 0, "lineas": 0}).to_list(20000)]
    hoy = today_date()
    por_cliente, tramos = {}, {"no_vencido": 0.0, "d1_30": 0.0, "d31_60": 0.0, "d61_90": 0.0, "d90": 0.0}
    pendientes = []
    for f in facts:
        if f["pendiente"] <= 0:
            continue
        dias = (hoy - date.fromisoformat(f["vencimiento"])).days if f.get("vencimiento") else 0
        k = "no_vencido" if dias <= 0 else "d1_30" if dias <= 30 else "d31_60" if dias <= 60 else "d61_90" if dias <= 90 else "d90"
        tramos[k] = r2(tramos[k] + f["pendiente"])
        cl = por_cliente.setdefault(f["cliente_id"], {"cliente_id": f["cliente_id"], "cliente_nombre": f["cliente_snapshot"]["nombre"],
                                                      "facturas": 0, "pendiente": 0.0, **{t: 0.0 for t in tramos}})
        cl["facturas"] += 1
        cl["pendiente"] = r2(cl["pendiente"] + f["pendiente"])
        cl[k] = r2(cl[k] + f["pendiente"])
        pendientes.append({**f, "dias_vencida": max(0, dias), "tramo": k})
    favor = await db.cobros.aggregate([{"$match": {"anulado": False, "exceso": {"$gt": 0}}},
                                       {"$group": {"_id": "$cliente_nombre", "s": {"$sum": "$exceso"}}}]).to_list(1000)
    return {"tramos": tramos, "total": r2(sum(tramos.values())), "por_cliente": sorted(por_cliente.values(), key=lambda x: -x["pendiente"]),
            "facturas": sorted(pendientes, key=lambda x: -x["dias_vencida"]), "saldos_a_favor": [{"cliente_nombre": x["_id"], "importe": r2(x["s"])} for x in favor]}
