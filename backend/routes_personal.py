import re
from datetime import date
from calendar import monthrange
from fastapi import APIRouter, Depends, HTTPException, Body
from core import db, new_id, now_iso, today, current_user, can_write, is_admin, audit, r2

router = APIRouter(prefix="/api/personal")

T_FIELDS = ("nombre", "apellidos", "nif", "nss", "fecha_nacimiento", "direccion", "telefono", "email", "fecha_alta", "fecha_baja",
            "puesto", "ambito", "tipo_contrato", "jornada", "salario_bruto", "complementos", "otros_conceptos", "ss_porcentaje",
            "asignaciones", "observaciones", "activo")
PUBLIC = ("id", "nombre", "apellidos", "puesto", "ambito", "fecha_alta", "fecha_baja", "activo", "tipo_asignacion")
DESTINOS = ("trabajo", "lugar", "contrato")
PERIODO_RX = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def sensitive(user: dict) -> bool:
    return user["rol"] == "admin" or bool(user.get("ver_datos_sensibles"))


async def need_sensitive(user: dict = Depends(current_user)) -> dict:
    if not sensitive(user):
        raise HTTPException(403, "No tiene permiso para ver datos salariales o personales")
    return user


async def need_sensitive_write(user: dict = Depends(can_write)) -> dict:
    if not sensitive(user):
        raise HTTPException(403, "No tiene permiso para modificar datos salariales o personales")
    return user


def tipo_asignacion(t: dict) -> str:
    if t.get("ambito") == "central":
        return "central"
    a = t.get("asignaciones") or []
    if not a:
        return "sin_imputar"
    if len(a) == 1 and a[0]["modo"] == "porcentaje" and float(a[0]["valor"]) == 100:
        return "exclusiva"
    return "compartida"


def coste_base(t: dict, var: dict, ss_default: float) -> dict:
    bruto = r2(t.get("salario_bruto"))
    compl = r2(t.get("complementos"))
    otros = r2(r2(t.get("otros_conceptos")) + r2(var.get("otros_variables")))
    he = r2(var.get("horas_extra_importe"))
    base = r2(bruto + compl + he + otros)
    pct = var.get("ss_porcentaje")
    origen = "periodo"
    if pct in (None, ""):
        pct, origen = (t.get("ss_porcentaje"), "trabajador") if t.get("ss_porcentaje") not in (None, "") else (ss_default, "general")
    pct = float(pct)
    ss = r2(base * pct / 100)
    return {"salario_bruto": bruto, "complementos": compl, "horas_extra_importe": he, "horas_extra_horas": float(var.get("horas_extra_horas") or 0),
            "otros_conceptos": otros, "base": base, "ss_porcentaje": pct, "ss_origen": origen, "ss_importe": ss, "coste_total": r2(base + ss)}


async def _destino_nombre(tipo: str, did: str) -> str | None:
    coll = {"trabajo": "trabajos", "lugar": "lugares", "contrato": "contratos"}[tipo]
    d = await db[coll].find_one({"id": did})
    if not d:
        return None
    return f"{d.get('referencia', '')} {d.get('titulo') or d.get('nombre') or d.get('concepto', '')}".strip()


async def _validar_asignaciones(asig: list, ambito: str, coste: float) -> list:
    if ambito == "central":
        if asig:
            raise HTTPException(400, "El personal de CENTRAL no se imputa a trabajos ni lugares")
        return []
    out, pct, imp, seen = [], 0.0, 0.0, set()
    for a in asig or []:
        if a.get("destino_tipo") not in DESTINOS or not a.get("destino_id"):
            raise HTTPException(400, "Destino de asignación no válido")
        if a.get("modo") not in ("porcentaje", "importe") or float(a.get("valor") or 0) <= 0:
            raise HTTPException(400, "Indique porcentaje o importe mayor que cero en cada asignación")
        key = (a["destino_tipo"], a["destino_id"])
        if key in seen:
            raise HTTPException(400, "Hay un destino repetido en las asignaciones")
        seen.add(key)
        nombre = await _destino_nombre(a["destino_tipo"], a["destino_id"])
        if not nombre:
            raise HTTPException(400, "El destino asignado no existe")
        v = r2(a["valor"])
        if a["modo"] == "porcentaje":
            pct += v
        else:
            imp += v
        out.append({"destino_tipo": a["destino_tipo"], "destino_id": a["destino_id"], "destino_nombre": nombre, "modo": a["modo"], "valor": v})
    if pct > 100.001:
        raise HTTPException(400, f"La suma de porcentajes ({pct:g} %) supera el 100 %")
    if r2(coste * pct / 100 + imp) > coste + 0.01:
        raise HTTPException(400, f"Las asignaciones ({r2(coste * pct / 100 + imp):.2f} €) superan el coste total estimado ({coste:.2f} €)")
    return out


async def _ss_default() -> float:
    emp = await db.empresa.find_one({"id": "empresa"}) or {}
    return float(emp.get("ss_porcentaje") or 0)


def _public(t: dict) -> dict:
    return {k: t.get(k) for k in PUBLIC}


@router.get("/trabajadores")
async def list_trabajadores(user: dict = Depends(current_user)):
    items = await db.trabajadores.find({}, {"_id": 0}).sort([("activo", -1), ("apellidos", 1)]).to_list(5000)
    ssd = await _ss_default()
    for t in items:
        t["tipo_asignacion"] = tipo_asignacion(t)
        t["coste_estimado"] = coste_base(t, {}, ssd)
    return items if sensitive(user) else [_public(t) for t in items]


@router.get("/trabajadores/{tid}")
async def get_trabajador(tid: str, user: dict = Depends(need_sensitive)):
    t = await db.trabajadores.find_one({"id": tid}, {"_id": 0})
    if not t:
        raise HTTPException(404, "No encontrado")
    t["tipo_asignacion"] = tipo_asignacion(t)
    t["coste_estimado"] = coste_base(t, {}, await _ss_default())
    t["historial"] = await db.costes_mensuales.find({"trabajador_id": tid}, {"_id": 0}).sort("periodo", -1).to_list(240)
    return t


async def _payload(data: dict) -> dict:
    t = {k: data.get(k) for k in T_FIELDS}
    if not t.get("nombre") or not t.get("fecha_alta"):
        raise HTTPException(400, "Nombre y fecha de alta son obligatorios")
    if t.get("ambito") not in ("explotacion", "central"):
        raise HTTPException(400, "Indique si el trabajador es de EXPLOTACIÓN o de CENTRAL")
    if t.get("fecha_baja") and t["fecha_baja"] < t["fecha_alta"]:
        raise HTTPException(400, "La fecha de baja es anterior a la de alta")
    for k in ("salario_bruto", "complementos", "otros_conceptos"):
        try:
            t[k] = r2(t.get(k))
        except (TypeError, ValueError):
            raise HTTPException(400, f"Importe no válido en {k}")
        if t[k] < 0:
            raise HTTPException(400, f"El importe de {k} no puede ser negativo")
    try:
        t["ss_porcentaje"] = None if t.get("ss_porcentaje") in (None, "") else float(t["ss_porcentaje"])
        for a in t.get("asignaciones") or []:
            a["valor"] = float(a.get("valor") or 0)
    except (TypeError, ValueError):
        raise HTTPException(400, "Porcentaje o importe no válido")
    t["nif"] = (t.get("nif") or "").upper().strip()
    t["activo"] = t.get("activo") is not False and not t.get("fecha_baja")
    coste = coste_base(t, {}, await _ss_default())["coste_total"]
    t["asignaciones"] = await _validar_asignaciones(t.get("asignaciones") or [], t["ambito"], coste)
    return t


@router.post("/trabajadores")
async def create_trabajador(data: dict = Body(...), user: dict = Depends(need_sensitive_write)):
    t = await _payload(data)
    t.update({"id": new_id(), "creado": now_iso(), "modificado": now_iso()})
    await db.trabajadores.insert_one(dict(t))
    await audit(user, "alta", "trabajador", t["id"], f"{t['nombre']} {t.get('apellidos') or ''} ({t['ambito']})")
    return t


@router.put("/trabajadores/{tid}")
async def update_trabajador(tid: str, data: dict = Body(...), user: dict = Depends(need_sensitive_write)):
    old = await db.trabajadores.find_one({"id": tid}, {"_id": 0})
    if not old:
        raise HTTPException(404, "No encontrado")
    t = await _payload(data)
    t["modificado"] = now_iso()
    cambios = [f"{k}: {old.get(k)} → {t.get(k)}" for k in ("ambito", "puesto", "salario_bruto", "complementos", "otros_conceptos", "ss_porcentaje", "fecha_baja") if old.get(k) != t.get(k)]
    if old.get("asignaciones") != t["asignaciones"]:
        cambios.append("asignaciones")
    await db.trabajadores.update_one({"id": tid}, {"$set": t})
    await audit(user, "modificacion", "trabajador", tid, "; ".join(cambios)[:800])
    return await db.trabajadores.find_one({"id": tid}, {"_id": 0})


# ---------------- Costes mensuales ----------------
def _check_periodo(p: str) -> tuple[str, str]:
    if not PERIODO_RX.match(p or ""):
        raise HTTPException(400, "Periodo no válido (AAAA-MM)")
    y, m = map(int, p.split("-"))
    return f"{p}-01", f"{p}-{monthrange(y, m)[1]:02d}"


async def _cierre(p: str) -> dict:
    return await db.cierres_personal.find_one({"periodo": p}, {"_id": 0}) or {"periodo": p, "estado": "abierto"}


async def _build_linea(t: dict, p: str, var: dict, ssd: float) -> dict:
    c = coste_base(t, var, ssd)
    imps, total_imp = [], 0.0
    tipo = tipo_asignacion(t)
    for a in (t.get("asignaciones") or []) if t["ambito"] == "explotacion" else []:
        imp = r2(c["coste_total"] * a["valor"] / 100) if a["modo"] == "porcentaje" else r2(a["valor"])
        imps.append({**a, "importe": imp})
        total_imp = r2(total_imp + imp)
    error = total_imp > c["coste_total"] + 0.01
    return {"trabajador_id": t["id"], "periodo": p, "nombre": f"{t['nombre']} {t.get('apellidos') or ''}".strip(), "puesto": t.get("puesto"),
            "ambito": t["ambito"], "tipo_asignacion": tipo, **c, "variables": var, "imputaciones": imps,
            "imputado_exclusivo": total_imp if tipo == "exclusiva" else 0.0, "imputado_compartido": total_imp if tipo == "compartida" else 0.0,
            "imputado": total_imp, "no_imputado": r2(c["coste_total"] - total_imp) if t["ambito"] == "explotacion" else 0.0,
            "error_imputacion": error}


async def _refresh(p: str):
    desde, hasta = _check_periodo(p)
    ssd = await _ss_default()
    trabajadores = await db.trabajadores.find({"fecha_alta": {"$lte": hasta}, "$or": [{"fecha_baja": None}, {"fecha_baja": ""}, {"fecha_baja": {"$gte": desde}}]}, {"_id": 0}).to_list(5000)
    ids = set()
    for t in trabajadores:
        ids.add(t["id"])
        old = await db.costes_mensuales.find_one({"trabajador_id": t["id"], "periodo": p}, {"_id": 0})
        linea = await _build_linea(t, p, (old or {}).get("variables") or {}, ssd)
        if old:
            await db.costes_mensuales.update_one({"id": old["id"]}, {"$set": {**linea, "modificado": now_iso()}})
        else:
            await db.costes_mensuales.insert_one({**linea, "id": new_id(), "estado": "borrador", "creado": now_iso(), "modificado": now_iso()})
    await db.costes_mensuales.delete_many({"periodo": p, "estado": "borrador", "trabajador_id": {"$nin": list(ids)}})


@router.get("/periodos/{p}")
async def get_periodo(p: str, user: dict = Depends(need_sensitive)):
    _check_periodo(p)
    cierre = await _cierre(p)
    if cierre["estado"] != "cerrado":
        await _refresh(p)
    lineas = await db.costes_mensuales.find({"periodo": p}, {"_id": 0}).sort([("ambito", -1), ("nombre", 1)]).to_list(5000)
    tot = {k: r2(sum(x[k] for x in lineas)) for k in ("base", "ss_importe", "coste_total", "imputado", "no_imputado", "salario_bruto", "complementos", "horas_extra_importe", "otros_conceptos")}
    tot["central"] = r2(sum(x["coste_total"] for x in lineas if x["ambito"] == "central"))
    tot["explotacion"] = r2(sum(x["coste_total"] for x in lineas if x["ambito"] == "explotacion"))
    return {"periodo": p, "cierre": cierre, "lineas": lineas, "totales": tot}


@router.put("/periodos/{p}/lineas/{tid}")
async def update_linea(p: str, tid: str, data: dict = Body(...), user: dict = Depends(need_sensitive_write)):
    _check_periodo(p)
    if (await _cierre(p))["estado"] == "cerrado":
        raise HTTPException(400, "El periodo está cerrado. Solo el administrador puede reabrirlo.")
    t = await db.trabajadores.find_one({"id": tid}, {"_id": 0})
    old = await db.costes_mensuales.find_one({"trabajador_id": tid, "periodo": p}, {"_id": 0})
    if not t or not old:
        raise HTTPException(404, "Línea no encontrada")
    var = {"horas_extra_horas": float(data.get("horas_extra_horas") or 0), "horas_extra_importe": r2(data.get("horas_extra_importe")),
           "otros_variables": r2(data.get("otros_variables")), "observaciones": data.get("observaciones", ""),
           "ss_porcentaje": None if data.get("ss_porcentaje") in (None, "") else float(data["ss_porcentaje"])}
    linea = await _build_linea(t, p, var, await _ss_default())
    if linea["error_imputacion"]:
        raise HTTPException(400, "Con estos importes las asignaciones fijas superarían el coste del trabajador")
    await db.costes_mensuales.update_one({"id": old["id"]}, {"$set": {**linea, "modificado": now_iso()}})
    await audit(user, "modificacion", "coste_mensual", old["id"], f"{linea['nombre']} {p}: HE {var['horas_extra_importe']}, otros {var['otros_variables']}, SS {var['ss_porcentaje']}")
    return linea


@router.post("/periodos/{p}/cerrar")
async def cerrar(p: str, user: dict = Depends(need_sensitive_write)):
    _check_periodo(p)
    if (await _cierre(p))["estado"] == "cerrado":
        raise HTTPException(400, "El periodo ya está cerrado")
    await _refresh(p)
    lineas = await db.costes_mensuales.find({"periodo": p}, {"_id": 0}).to_list(5000)
    malos = [x["nombre"] for x in lineas if x["error_imputacion"]]
    if malos:
        raise HTTPException(400, "Imputación superior al coste en: " + ", ".join(malos))
    if not lineas:
        raise HTTPException(400, "No hay trabajadores de alta en ese periodo")
    total = r2(sum(x["coste_total"] for x in lineas))
    await db.costes_mensuales.update_many({"periodo": p}, {"$set": {"estado": "cerrado"}})
    doc = {"periodo": p, "estado": "cerrado", "cerrado_por": user["username"], "cerrado_en": now_iso(), "trabajadores": len(lineas), "coste_total": total}
    await db.cierres_personal.replace_one({"periodo": p}, doc, upsert=True)
    await audit(user, "cierre", "personal", p, f"{len(lineas)} trabajadores, coste {total}")
    return doc


@router.post("/periodos/{p}/reabrir")
async def reabrir(p: str, data: dict = Body(...), user: dict = Depends(is_admin)):
    _check_periodo(p)
    if not data.get("motivo"):
        raise HTTPException(400, "Indique el motivo de la reapertura")
    c = await _cierre(p)
    if c["estado"] != "cerrado":
        raise HTTPException(400, "El periodo no está cerrado")
    await db.costes_mensuales.update_many({"periodo": p}, {"$set": {"estado": "borrador"}})
    await db.cierres_personal.update_one({"periodo": p}, {"$set": {"estado": "abierto"}, "$push": {"reaperturas": {"fecha": now_iso(), "usuario": user["username"], "motivo": data["motivo"]}}})
    await audit(user, "reapertura", "personal", p, data["motivo"])
    return await _cierre(p)


@router.get("/cierres")
async def list_cierres(user: dict = Depends(need_sensitive)):
    return await db.cierres_personal.find({}, {"_id": 0}).sort("periodo", -1).to_list(500)


async def ensure_open_months(desde: str | None = None, hasta: str | None = None):
    first = await db.trabajadores.find_one({}, sort=[("fecha_alta", 1)])
    if not first:
        return
    start = max(first["fecha_alta"][:7], desde or "0000-00")
    end = min(today()[:7], hasta or "9999-99")
    cerrados = {c["periodo"] for c in await db.cierres_personal.find({"estado": "cerrado"}, {"periodo": 1}).to_list(1000)}
    y, m = map(int, start.split("-"))
    while f"{y}-{m:02d}" <= end:
        p = f"{y}-{m:02d}"
        if p not in cerrados:
            await _refresh(p)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


# ---------------- Informe de personal ----------------
@router.get("/informe")
async def informe(desde: str, hasta: str, user: dict = Depends(need_sensitive)):
    _check_periodo(desde)
    _check_periodo(hasta)
    await ensure_open_months(desde, hasta)
    lineas = await db.costes_mensuales.find({"periodo": {"$gte": desde, "$lte": hasta}}, {"_id": 0}).sort("periodo", 1).to_list(50000)
    abiertos = sorted({x["periodo"] for x in lineas if x["estado"] != "cerrado"})
    keys = ("salario_bruto", "complementos", "horas_extra_importe", "otros_conceptos", "base", "ss_importe", "coste_total", "imputado", "no_imputado")
    por_trab, por_mes, por_destino = {}, {}, {}
    for x in lineas:
        t = por_trab.setdefault(x["trabajador_id"], {"trabajador_id": x["trabajador_id"], "nombre": x["nombre"], "puesto": x.get("puesto"),
                                                       "ambito": x["ambito"], "tipo_asignacion": x["tipo_asignacion"], "meses": 0, **{k: 0.0 for k in keys}})
        t["meses"] += 1
        t["ambito"], t["tipo_asignacion"] = x["ambito"], x["tipo_asignacion"]
        m = por_mes.setdefault(x["periodo"], {"periodo": x["periodo"], "explotacion": 0.0, "central": 0.0, **{k: 0.0 for k in keys}})
        for k in keys:
            t[k] = r2(t[k] + x[k])
            m[k] = r2(m[k] + x[k])
        m[x["ambito"]] = r2(m[x["ambito"]] + x["coste_total"])
        for i in x["imputaciones"]:
            d = por_destino.setdefault((i["destino_tipo"], i["destino_id"]), {"destino_tipo": i["destino_tipo"], "destino_nombre": i["destino_nombre"], "importe": 0.0, "trabajadores": set()})
            d["importe"] = r2(d["importe"] + i["importe"])
            d["trabajadores"].add(x["nombre"])
    expl = [x for x in lineas if x["ambito"] == "explotacion"]
    resumen = {
        "coste_total": r2(sum(x["coste_total"] for x in lineas)),
        "explotacion_exclusivo": r2(sum(x["imputado_exclusivo"] for x in expl)),
        "explotacion_compartido": r2(sum(x["imputado_compartido"] for x in expl)),
        "explotacion_no_imputado": r2(sum(x["no_imputado"] for x in expl)),
        "explotacion_total": r2(sum(x["coste_total"] for x in expl)),
        "central_total": r2(sum(x["coste_total"] for x in lineas if x["ambito"] == "central")),
        "ss_total": r2(sum(x["ss_importe"] for x in lineas)),
        "salarios_total": r2(sum(x["salario_bruto"] for x in lineas)),
        "complementos_he_total": r2(sum(x["complementos"] + x["horas_extra_importe"] for x in lineas)),
    }
    destinos = [{**d, "trabajadores": sorted(d["trabajadores"])} for d in por_destino.values()]
    return {"desde": desde, "hasta": hasta, "periodos_abiertos": abiertos, "resumen": resumen,
            "por_trabajador": sorted(por_trab.values(), key=lambda x: (x["ambito"], x["nombre"])),
            "por_mes": list(por_mes.values()), "por_destino": sorted(destinos, key=lambda x: -x["importe"])}


async def personal_imputado(destino_tipo: str, destino_id: str) -> float:
    agg = await db.costes_mensuales.aggregate([
        {"$match": {"imputaciones.destino_id": destino_id}}, {"$unwind": "$imputaciones"},
        {"$match": {"imputaciones.destino_id": destino_id, "imputaciones.destino_tipo": destino_tipo}},
        {"$group": {"_id": None, "s": {"$sum": "$imputaciones.importe"}}}]).to_list(1)
    return r2(agg[0]["s"]) if agg else 0.0


async def personal_periodo(desde: str, hasta: str) -> dict:
    await ensure_open_months(desde[:7], hasta[:7])
    lineas = await db.costes_mensuales.find({"periodo": {"$gte": desde[:7], "$lte": hasta[:7]}}, {"_id": 0, "ambito": 1, "coste_total": 1}).to_list(50000)
    return {"explotacion": r2(sum(x["coste_total"] for x in lineas if x["ambito"] == "explotacion")),
            "central": r2(sum(x["coste_total"] for x in lineas if x["ambito"] == "central"))}
