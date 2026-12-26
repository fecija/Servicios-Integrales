import io
from calendar import monthrange
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
from reportlab.lib.styles import ParagraphStyle
from core import db, current_user, r2, now_madrid
from routes_personal import ensure_open_months, sensitive, informe as informe_personal
from routes_facturas import saldos
from pdf import eur, fecha

router = APIRouter(prefix="/api/informes")
CAT_B = {"materiales": "materiales", "subcontratas": "subcontratas", "maquinaria": "otros", "vehiculos": "otros", "otros_directos": "otros"}
CAT_E = {"alquileres": "alquileres", "suministros": "alquileres", "telefonia": "alquileres", "administrativos": "administrativos",
         "asesoria": "administrativos", "seguros": "otros", "otros_generales": "otros"}


def _rng(desde, hasta):
    if not desde or not hasta or desde > hasta:
        raise HTTPException(400, "Indique un periodo válido")
    return {"$gte": desde, "$lte": hasta}


async def _facturas(desde, hasta, extra=None):
    return await db.facturas.find({"estado": "emitida", "fecha": _rng(desde, hasta), **(extra or {})}, {"_id": 0}).to_list(50000)


async def _cobros(desde, hasta, ids=None):
    q = {"anulado": False, "fecha": _rng(desde, hasta)}
    if ids is not None:
        q["factura_id"] = {"$in": list(ids)}
    return await db.cobros.find(q, {"_id": 0}).to_list(50000)


async def _gastos(desde, hasta, extra=None):
    return await db.gastos.find({"anulado": {"$ne": True}, "fecha": _rng(desde, hasta), **(extra or {})}, {"_id": 0}).to_list(50000)


async def _personal_lines(desde, hasta):
    await ensure_open_months(desde[:7], hasta[:7])
    return await db.costes_mensuales.find({"periodo": {"$gte": desde[:7], "$lte": hasta[:7]}}, {"_id": 0}).to_list(50000)


def _imput(lines, tipo, did):
    return r2(sum(i["importe"] for x in lines for i in x["imputaciones"] if i["destino_tipo"] == tipo and i["destino_id"] == did))


def _res(ing, gastos, pers):
    res = r2(ing - gastos - pers)
    return res, (r2(res / ing * 100) if ing else None)


@router.get("/trabajos")
async def inf_trabajos(desde: str, hasta: str, estado: str = "", user: dict = Depends(current_user)):
    facts, gastos, lines = await _facturas(desde, hasta, {"trabajo_id": {"$ne": None}}), await _gastos(desde, hasta), await _personal_lines(desde, hasta)
    cobros = await _cobros(desde, hasta, {f["id"] for f in facts} | {f["id"] for f in await db.facturas.find({"trabajo_id": {"$ne": None}}, {"id": 1}).to_list(50000)})
    fac_trab = {f["id"]: f["trabajo_id"] for f in await db.facturas.find({"trabajo_id": {"$ne": None}}, {"_id": 0, "id": 1, "trabajo_id": 1}).to_list(50000)}
    q = {"estado": estado} if estado else {}
    out = []
    for t in await db.trabajos.find(q, {"_id": 0}).sort("referencia", 1).to_list(5000):
        fac = r2(sum(f["base_imponible"] for f in facts if f["trabajo_id"] == t["id"]))
        cob = r2(sum(c["importe"] for c in cobros if fac_trab.get(c["factura_id"]) == t["id"]))
        gas = r2(sum(g["coste"] for g in gastos if g.get("trabajo_id") == t["id"] or (t.get("presupuesto_id") and g.get("presupuesto_id") == t["presupuesto_id"] and not g.get("trabajo_id"))))
        per = _imput(lines, "trabajo", t["id"])
        if not (fac or cob or gas or per) and t["estado"] in ("cerrado", "anulado"):
            continue
        res, margen = _res(fac, gas, per)
        out.append({"id": t["id"], "referencia": t["referencia"], "cliente": t["cliente_nombre"], "descripcion": t["titulo"], "estado": t["estado"],
                    "presupuestado": r2(t.get("importe_presupuestado")), "facturado": fac, "cobrado": cob, "gastos": gas, "personal": per,
                    "resultado": res, "margen": margen})
    return {"desde": desde, "hasta": hasta, "filas": out, "totales": _tot(out, ("presupuestado", "facturado", "cobrado", "gastos", "personal", "resultado"))}


def _tot(rows, keys):
    return {k: r2(sum(r[k] or 0 for r in rows)) for k in keys}


@router.get("/lugares")
async def inf_lugares(desde: str, hasta: str, user: dict = Depends(current_user)):
    facts, gastos, lines = await _facturas(desde, hasta), await _gastos(desde, hasta), await _personal_lines(desde, hasta)
    cobros = await _cobros(desde, hasta)
    fac_lugar = {f["id"]: (f.get("lugar_id"), bool(f.get("contrato_id"))) for f in await db.facturas.find({"lugar_id": {"$ne": None}}, {"_id": 0, "id": 1, "lugar_id": 1, "contrato_id": 1}).to_list(50000)}
    contratos = await db.contratos.find({}, {"_id": 0}).to_list(5000)
    trabajos = await db.trabajos.find({}, {"_id": 0, "id": 1, "lugar_id": 1}).to_list(5000)
    out = []
    for lg in await db.lugares.find({}, {"_id": 0}).to_list(5000):
        lid = lg["id"]
        cont = [c for c in contratos if c.get("lugar_id") == lid]
        cont_txt = ", ".join(f"{c['concepto']} ({c['periodicidad']})" for c in cont if c["estado"] == "activo")
        ing_c = r2(sum(f["base_imponible"] for f in facts if f.get("lugar_id") == lid and f.get("contrato_id")))
        ing_p = r2(sum(f["base_imponible"] for f in facts if f.get("lugar_id") == lid and not f.get("contrato_id")))
        cob = r2(sum(c["importe"] for c in cobros if fac_lugar.get(c["factura_id"], (None,))[0] == lid))
        gas = r2(sum(g["coste"] for g in gastos if g.get("lugar_id") == lid and g["ambito"] == "explotacion"))
        per = r2(_imput(lines, "lugar", lid) + sum(_imput(lines, "contrato", c["id"]) for c in cont)
                 + sum(_imput(lines, "trabajo", t["id"]) for t in trabajos if t.get("lugar_id") == lid))
        if not (ing_c or ing_p or cob or gas or per or cont_txt):
            continue
        cli = await db.clientes.find_one({"id": lg["cliente_id"]}, {"nombre": 1})
        res, margen = _res(ing_c + ing_p, gas, per)
        out.append({"id": lid, "cliente": (cli or {}).get("nombre", ""), "lugar": lg["nombre"], "servicios": cont_txt, "ingresos_continuados": ing_c,
                    "ingresos_puntuales": ing_p, "facturado": r2(ing_c + ing_p), "cobrado": cob, "gastos": gas, "personal": per, "resultado": res, "margen": margen})
    return {"desde": desde, "hasta": hasta, "filas": out,
            "totales": _tot(out, ("ingresos_continuados", "ingresos_puntuales", "facturado", "cobrado", "gastos", "personal", "resultado"))}


@router.get("/general")
async def inf_general(desde: str, hasta: str, user: dict = Depends(current_user)):
    facts, gastos, lines = await _facturas(desde, hasta), await _gastos(desde, hasta), await _personal_lines(desde, hasta)
    a_trab = r2(sum(f["base_imponible"] for f in facts if not f.get("contrato_id") and (f.get("trabajo_id") or f["clase"] in ("trabajo", "parcial"))))
    a_cont = r2(sum(f["base_imponible"] for f in facts if f.get("contrato_id") or f["clase"] == "periodica"))
    a_otros = r2(sum(f["base_imponible"] for f in facts) - a_trab - a_cont)
    A = {"trabajos": a_trab, "continuados": a_cont, "otros": a_otros, "total": r2(a_trab + a_cont + a_otros)}
    B = {"materiales": 0.0, "subcontratas": 0.0, "otros": 0.0}
    E = {"personal_central": 0.0, "alquileres": 0.0, "administrativos": 0.0, "otros": 0.0}
    for g in gastos:
        if g["ambito"] == "explotacion":
            k = CAT_B.get(g["categoria"], "otros")
            B[k] = r2(B[k] + g["coste"])
        else:
            k = CAT_E.get(g["categoria"], "otros")
            E[k] = r2(E[k] + g["coste"])
    B["total"] = r2(B["materiales"] + B["subcontratas"] + B["otros"])
    expl = [x for x in lines if x["ambito"] == "explotacion"]
    C = {"asignado": r2(sum(x["imputado_exclusivo"] for x in expl)), "compartido": r2(sum(x["imputado_compartido"] for x in expl)),
         "no_asignado": r2(sum(x["no_imputado"] for x in expl))}
    C["total"] = r2(sum(x["coste_total"] for x in expl))
    E["personal_central"] = r2(sum(x["coste_total"] for x in lines if x["ambito"] == "central"))
    E["total"] = r2(E["personal_central"] + E["alquileres"] + E["administrativos"] + E["otros"])
    D = r2(A["total"] - B["total"] - C["total"])
    F = r2(D - E["total"])
    cobros = await _cobros(desde, hasta)
    sal = await saldos(user)
    abiertos = sorted({x["periodo"] for x in lines if x["estado"] != "cerrado"})
    return {"desde": desde, "hasta": hasta, "A": A, "B": B, "C": C, "D": D, "E": E, "F": F,
            "margen_explotacion": r2(D / A["total"] * 100) if A["total"] else None, "margen_final": r2(F / A["total"] * 100) if A["total"] else None,
            "tesoreria": {"facturado_con_iva": r2(sum(f["total"] for f in facts)), "cobrado": r2(sum(c["importe"] for c in cobros)),
                          "pendiente_cobro": sal["total"],
                          "gastos_pagados": r2(sum(g["total"] for g in gastos if g["estado_pago"] == "pagado")),
                          "gastos_pendientes": r2(sum(g["total"] for g in gastos if g["estado_pago"] == "pendiente"))},
            "personal_meses_abiertos": abiertos}


@router.get("/clientes")
async def inf_clientes(desde: str, hasta: str, user: dict = Depends(current_user)):
    facts, gastos, lines = await _facturas(desde, hasta), await _gastos(desde, hasta, {"ambito": "explotacion"}), await _personal_lines(desde, hasta)
    cobros = await _cobros(desde, hasta)
    trabajos = await db.trabajos.find({}, {"_id": 0, "id": 1, "cliente_id": 1}).to_list(5000)
    lugares = await db.lugares.find({}, {"_id": 0, "id": 1, "cliente_id": 1}).to_list(5000)
    contratos = await db.contratos.find({}, {"_id": 0, "id": 1, "cliente_id": 1}).to_list(5000)
    owner = {("trabajo", t["id"]): t["cliente_id"] for t in trabajos} | {("lugar", x["id"]): x["cliente_id"] for x in lugares} | {("contrato", c["id"]): c["cliente_id"] for c in contratos}
    pers = {}
    for x in lines:
        for i in x["imputaciones"]:
            cid = owner.get((i["destino_tipo"], i["destino_id"]))
            pers[cid] = r2(pers.get(cid, 0) + i["importe"])
    out = []
    for c in await db.clientes.find({}, {"_id": 0}).sort("nombre", 1).to_list(5000):
        fac = r2(sum(f["base_imponible"] for f in facts if f["cliente_id"] == c["id"]))
        cob = r2(sum(x["importe"] for x in cobros if x["cliente_id"] == c["id"]))
        gas = r2(sum(g["coste"] for g in gastos if g.get("cliente_id") == c["id"]))
        per = pers.get(c["id"], 0.0)
        if not (fac or cob or gas or per):
            continue
        res, margen = _res(fac, gas, per)
        out.append({"id": c["id"], "cliente": c["nombre"], "facturado": fac, "cobrado": cob, "gastos": gas, "personal": per, "resultado": res, "margen": margen})
    return {"desde": desde, "hasta": hasta, "filas": out, "totales": _tot(out, ("facturado", "cobrado", "gastos", "personal", "resultado"))}


@router.get("/servicios")
async def inf_servicios(desde: str, hasta: str, user: dict = Depends(current_user)):
    cat = {s["id"]: s.get("categoria") or "Otros" for s in await db.catalogo.find({}, {"_id": 0, "id": 1, "categoria": 1}).to_list(5000)}
    agg = {}
    for f in await _facturas(desde, hasta):
        for ln in f["lineas"]:
            k = cat.get(ln.get("servicio_id"), "Líneas libres (sin categoría)")
            a = agg.setdefault(k, {"categoria": k, "facturado": 0.0, "lineas": 0})
            a["facturado"] = r2(a["facturado"] + ln["importe"])
            a["lineas"] += 1
    rows = sorted(agg.values(), key=lambda x: -x["facturado"])
    return {"desde": desde, "hasta": hasta, "filas": rows, "totales": _tot(rows, ("facturado",))}


@router.get("/mensual")
async def inf_mensual(desde: str, hasta: str, user: dict = Depends(current_user)):
    facts, gastos, lines = await _facturas(desde, hasta), await _gastos(desde, hasta), await _personal_lines(desde, hasta)
    cobros = await _cobros(desde, hasta)
    meses = {}

    def m(p):
        return meses.setdefault(p, {"mes": p, "facturado": 0.0, "cobrado": 0.0, "gastos_directos": 0.0, "personal_explotacion": 0.0, "central": 0.0})
    y, mo = int(desde[:4]), int(desde[5:7])
    while f"{y}-{mo:02d}" <= hasta[:7]:
        m(f"{y}-{mo:02d}")
        y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
    for f in facts:
        m(f["fecha"][:7])["facturado"] += f["base_imponible"]
    for c in cobros:
        m(c["fecha"][:7])["cobrado"] += c["importe"]
    for g in gastos:
        m(g["fecha"][:7])["gastos_directos" if g["ambito"] == "explotacion" else "central"] += g["coste"]
    for x in lines:
        m(x["periodo"])["personal_explotacion" if x["ambito"] == "explotacion" else "central"] += x["coste_total"]
    rows = []
    for k in sorted(meses):
        r = {a: (r2(b) if isinstance(b, float) else b) for a, b in meses[k].items()}
        r["resultado_explotacion"] = r2(r["facturado"] - r["gastos_directos"] - r["personal_explotacion"])
        r["resultado"] = r2(r["resultado_explotacion"] - r["central"])
        rows.append(r)
    return {"desde": desde, "hasta": hasta, "filas": rows,
            "totales": _tot(rows, ("facturado", "cobrado", "gastos_directos", "personal_explotacion", "central", "resultado_explotacion", "resultado"))}


# ---------------- Exportación ----------------
TRAT_LABEL = {"sujeto": "Sujeto", "exento": "Exento", "no_sujeto": "No sujeto", "isp": "Inv. sujeto pasivo", "sin_iva": "Sin IVA", "suplido": "Suplido"}


def _clave(trat, tipo):
    return f"{tipo:g} %" if trat == "sujeto" else TRAT_LABEL.get(trat, trat)


@router.get("/emitidas")
async def inf_emitidas(desde: str, hasta: str, user: dict = Depends(current_user)):
    facts = await db.facturas.find({"estado": {"$in": ["emitida", "anulada"]}, "fecha": _rng(desde, hasta)}, {"_id": 0, "lineas": 0}).sort([("serie", 1), ("numero", 1)]).to_list(50000)
    orig_ids = [f["factura_rectificada_id"] for f in facts if f.get("importe_rectificado") and f.get("factura_rectificada_id")]
    originales = {o["id"]: o for o in await db.facturas.find({"id": {"$in": orig_ids}}, {"_id": 0, "id": 1, "desglose_iva": 1}).to_list(50000)}
    filas, por_tipo = [], {}
    tot = {"base": 0.0, "cuota": 0.0, "total": 0.0}
    for f in facts:
        cs = f.get("cliente_snapshot") or {}
        anulada = f["estado"] == "anulada"
        des = [dict(x) for x in f.get("desglose_iva") or []]
        if not anulada and f.get("importe_rectificado"):
            for x in (originales.get(f.get("factura_rectificada_id")) or {}).get("desglose_iva") or []:
                des.append({**x, "base": -x["base"], "cuota": -x["cuota"]})
        if not anulada:
            for x in des:
                k = (x["tratamiento_iva"], float(x.get("tipo_iva") or 0))
                t = por_tipo.setdefault(k, {"clave": _clave(*k), "tratamiento_iva": k[0], "tipo_iva": k[1], "base": 0.0, "cuota": 0.0})
                t["base"], t["cuota"] = r2(t["base"] + x["base"]), r2(t["cuota"] + x["cuota"])
            ef_b, ef_c = r2(sum(x["base"] for x in des)), r2(sum(x["cuota"] for x in des))
            tot["base"], tot["cuota"], tot["total"] = r2(tot["base"] + ef_b), r2(tot["cuota"] + ef_c), r2(tot["total"] + ef_b + ef_c)
        filas.append({"id": f["id"], "numero": f["numero"], "fecha": f["fecha"], "cliente": cs.get("nombre"), "nif": cs.get("nif"),
                      "clase": f.get("clase"), "tipo_factura": f.get("tipo_factura"), "rectifica": f.get("factura_rectificada_numero"),
                      "sustitucion": bool(f.get("importe_rectificado")), "estado": f["estado"],
                      "desglose": "; ".join(f"{_clave(x['tratamiento_iva'], float(x.get('tipo_iva') or 0))}: {eur(x['base'])} / {eur(x['cuota'])}" for x in f.get("desglose_iva") or []),
                      "base": f["base_imponible"], "cuota": f["cuota_iva"], "total": f["total"]})
    return {"filas": filas, "totales": tot, "por_tipo": sorted(por_tipo.values(), key=lambda x: (x["tratamiento_iva"] != "sujeto", -x["tipo_iva"])),
            "num_facturas": len([x for x in filas if x["estado"] == "emitida"]), "num_anuladas": len([x for x in filas if x["estado"] == "anulada"])}


@router.get("/recibidas")
async def inf_recibidas(desde: str, hasta: str, user: dict = Depends(current_user)):
    gastos = sorted(await _gastos(desde, hasta), key=lambda g: (g["fecha"], g.get("numero") or ""))
    nifs = {p["id"]: p.get("nif") for p in await db.proveedores.find({}, {"_id": 0, "id": 1, "nif": 1}).to_list(20000)}
    filas, por_tipo = [], {}
    keys = ("base", "cuota", "iva_deducible", "iva_no_deducible", "total")
    tot = {k: 0.0 for k in keys}
    for g in gastos:
        trat, tipo = g.get("tratamiento_iva") or "sujeto", float(g.get("tipo_iva") or 0)
        filas.append({"id": g["id"], "numero": g.get("numero"), "fecha": g["fecha"], "justificante": g.get("numero_justificante"),
                      "proveedor": g.get("proveedor_nombre"), "nif": nifs.get(g.get("proveedor_id")), "concepto": g.get("concepto"),
                      "ambito": g.get("ambito"), "tratamiento": _clave(trat, tipo), "tratamiento_iva": trat, "tipo_iva": tipo,
                      "estado_pago": g.get("estado_pago"), **{k: r2(g.get(k)) for k in keys}})
        for k in keys:
            tot[k] = r2(tot[k] + r2(g.get(k)))
        t = por_tipo.setdefault((trat, tipo), {"clave": _clave(trat, tipo), "tratamiento_iva": trat, "tipo_iva": tipo, **{k: 0.0 for k in keys}})
        for k in keys:
            t[k] = r2(t[k] + r2(g.get(k)))
    return {"filas": filas, "totales": tot, "por_tipo": sorted(por_tipo.values(), key=lambda x: (x["tratamiento_iva"] != "sujeto", -x["tipo_iva"]))}


@router.get("/iva")
async def inf_iva(desde: str, hasta: str, user: dict = Depends(current_user)):
    em, rec = await inf_emitidas(desde, hasta, user=user), await inf_recibidas(desde, hasta, user=user)
    repercutido = [x for x in em["por_tipo"] if x["tratamiento_iva"] == "sujeto"]
    otras_emitidas = [x for x in em["por_tipo"] if x["tratamiento_iva"] != "sujeto"]
    isp = [x for x in rec["por_tipo"] if x["tratamiento_iva"] == "isp"]
    deducible = [{"clave": x["clave"], "base": x["base"] if x["iva_deducible"] else 0.0, "cuota": x["iva_deducible"]} for x in rec["por_tipo"]
                 if x["tratamiento_iva"] in ("sujeto", "isp") and x["iva_deducible"]]
    no_deducible = r2(sum(x["iva_no_deducible"] for x in rec["por_tipo"]))
    t_rep = r2(sum(x["cuota"] for x in repercutido))
    t_isp = r2(sum(x["cuota"] for x in isp))
    t_ded = r2(sum(x["cuota"] for x in deducible))
    resultado = r2(t_rep + t_isp - t_ded)
    meses = {}
    for f in em["filas"]:
        if f["estado"] == "emitida":
            meses.setdefault(f["fecha"][:7], {"mes": f["fecha"][:7], "repercutido": 0.0, "deducible": 0.0})
    for g in rec["filas"]:
        meses.setdefault(g["fecha"][:7], {"mes": g["fecha"][:7], "repercutido": 0.0, "deducible": 0.0})
    for m in meses.values():
        y, mm = map(int, m["mes"].split("-"))
        fin = f"{m['mes']}-{monthrange(y, mm)[1]:02d}"
        d0, d1 = max(desde, f"{m['mes']}-01"), min(hasta, fin)
        e2, r2_ = await inf_emitidas(d0, d1, user=user), await inf_recibidas(d0, d1, user=user)
        m["repercutido"] = r2(sum(x["cuota"] for x in e2["por_tipo"] if x["tratamiento_iva"] == "sujeto") + sum(x["cuota"] for x in r2_["por_tipo"] if x["tratamiento_iva"] == "isp"))
        m["deducible"] = r2(sum(x["iva_deducible"] for x in r2_["por_tipo"]))
        m["resultado"] = r2(m["repercutido"] - m["deducible"])
    return {"repercutido": repercutido, "otras_emitidas": otras_emitidas, "isp_recibidas": isp, "deducible": deducible,
            "totales": {"repercutido": t_rep, "isp_autorepercutido": t_isp, "total_devengado": r2(t_rep + t_isp), "deducible": t_ded,
                        "no_deducible": no_deducible, "resultado": resultado},
            "situacion": "a_ingresar" if resultado > 0 else ("a_compensar" if resultado < 0 else "sin_actividad"),
            "por_mes": sorted(meses.values(), key=lambda x: x["mes"]), "num_emitidas": em["num_facturas"], "num_recibidas": len(rec["filas"])}


def _pct(v):
    return "—" if v is None else f"{v:.1f} %".replace(".", ",")


def _sections(tipo: str, d: dict) -> list:
    money = lambda keys: lambda r: [eur(r[k]) for k in keys]  # noqa: E731
    if tipo == "general":
        A, B, C, E = d["A"], d["B"], d["C"], d["E"]
        rows = [["A. INGRESOS DE EXPLOTACIÓN", ""], ["Facturación de trabajos y obras", eur(A["trabajos"])], ["Facturación de servicios continuados", eur(A["continuados"])],
                ["Otros ingresos de explotación", eur(A["otros"])], ["Total ingresos", eur(A["total"])],
                ["B. GASTOS DIRECTOS DE EXPLOTACIÓN", ""], ["Materiales y suministros", eur(B["materiales"])], ["Subcontrataciones", eur(B["subcontratas"])],
                ["Otros gastos directos", eur(B["otros"])], ["Total gastos directos", eur(B["total"])],
                ["C. COSTES DE PERSONAL DE EXPLOTACIÓN", ""], ["Personal asignado a trabajos", eur(C["asignado"])], ["Personal compartido", eur(C["compartido"])],
                ["Personal no asignado a trabajos concretos", eur(C["no_asignado"])], ["Total personal de explotación", eur(C["total"])],
                ["D. RESULTADO DE EXPLOTACIÓN ANTES DE GASTOS GENERALES", eur(d["D"])],
                ["E. GASTOS GENERALES Y CENTRAL", ""], ["Personal de oficina central", eur(E["personal_central"])], ["Alquileres y suministros", eur(E["alquileres"])],
                ["Gastos administrativos", eur(E["administrativos"])], ["Otros gastos generales", eur(E["otros"])], ["Total gastos generales", eur(E["total"])],
                ["F. RESULTADO FINAL DE LA EMPRESA", eur(d["F"])]]
        t = d["tesoreria"]
        tes = [["Facturado (IVA incluido)", eur(t["facturado_con_iva"])], ["Cobrado en el periodo", eur(t["cobrado"])], ["Pendiente de cobro (total)", eur(t["pendiente_cobro"])],
               ["Gastos pagados", eur(t["gastos_pagados"])], ["Gastos pendientes de pago", eur(t["gastos_pendientes"])]]
        return [("Cuenta de resultados de gestión", ["Concepto", "Importe"], rows), ("Tesorería (no forma parte del resultado)", ["Concepto", "Importe"], tes)]
    if tipo == "trabajos":
        k = ("presupuestado", "facturado", "cobrado", "gastos", "personal", "resultado")
        rows = [[r["referencia"], r["cliente"], r["descripcion"], *money(k)(r), _pct(r["margen"])] for r in d["filas"]]
        rows.append(["TOTAL", "", "", *money(k)(d["totales"]), ""])
        return [("Rentabilidad por trabajo", ["Ref.", "Cliente", "Descripción", "Presupuestado", "Facturado", "Cobrado", "Gastos directos", "Personal", "Resultado", "Margen"], rows)]
    if tipo == "lugares":
        k = ("ingresos_continuados", "ingresos_puntuales", "cobrado", "gastos", "personal", "resultado")
        rows = [[r["cliente"], r["lugar"], r["servicios"], *money(k)(r), _pct(r["margen"])] for r in d["filas"]]
        rows.append(["TOTAL", "", "", *money(k)(d["totales"]), ""])
        return [("Rentabilidad por lugar de trabajo", ["Cliente", "Lugar", "Servicios contratados", "Continuados", "Puntuales", "Cobros", "Gastos directos", "Personal", "Resultado", "Margen"], rows)]
    if tipo == "clientes":
        k = ("facturado", "cobrado", "gastos", "personal", "resultado")
        rows = [[r["cliente"], *money(k)(r), _pct(r["margen"])] for r in d["filas"]] + [["TOTAL", *money(k)(d["totales"]), ""]]
        return [("Rentabilidad por cliente", ["Cliente", "Facturado", "Cobrado", "Gastos directos", "Personal", "Resultado", "Margen"], rows)]
    if tipo == "servicios":
        rows = [[r["categoria"], str(r["lineas"]), eur(r["facturado"])] for r in d["filas"]] + [["TOTAL", "", eur(d["totales"]["facturado"])]]
        return [("Facturación por tipo de servicio", ["Tipo de servicio", "Líneas", "Facturado (base)"], rows)]
    if tipo == "mensual":
        k = ("facturado", "cobrado", "gastos_directos", "personal_explotacion", "central", "resultado_explotacion", "resultado")
        rows = [[f"{r['mes'][5:]}/{r['mes'][:4]}", *money(k)(r)] for r in d["filas"]] + [["TOTAL", *money(k)(d["totales"])]]
        return [("Resumen mensual de ingresos y gastos", ["Mes", "Facturado", "Cobrado", "Gastos directos", "Personal expl.", "CENTRAL", "Res. explotación", "Resultado"], rows)]
    if tipo == "cobros":
        rows = [[f["numero"], f["cliente_snapshot"]["nombre"], fecha(f["fecha"]), fecha(f.get("vencimiento")), f["estado_cobro"], str(f["dias_vencida"]),
                 eur(f["total"]), eur(f["cobrado"]), eur(f["pendiente"])] for f in d["facturas"]]
        tr = d["tramos"]
        cli = [[c["cliente_nombre"], eur(c["no_vencido"]), eur(c["d1_30"]), eur(c["d31_60"]), eur(c["d61_90"]), eur(c["d90"]), eur(c["pendiente"])] for c in d["por_cliente"]]
        cli.append(["TOTAL", eur(tr["no_vencido"]), eur(tr["d1_30"]), eur(tr["d31_60"]), eur(tr["d61_90"]), eur(tr["d90"]), eur(d["total"])])
        return [("Facturas pendientes de cobro", ["Factura", "Cliente", "Emisión", "Vencimiento", "Estado", "Días vencida", "Total", "Cobrado", "Pendiente"], rows),
                ("Saldos por cliente y antigüedad", ["Cliente", "No vencido", "1-30", "31-60", "61-90", ">90", "Total"], cli)]
    if tipo == "personal":
        k = ("salario_bruto", "complementos", "horas_extra_importe", "ss_importe", "coste_total", "imputado", "no_imputado")
        rows = [[t["nombre"], t["ambito"], str(t["meses"]), *money(k)(t)] for t in d["por_trabajador"]]
        r = d["resumen"]
        res = [["Coste total de personal", eur(r["coste_total"])], ["Explotación asignado", eur(r["explotacion_exclusivo"])], ["Explotación compartido", eur(r["explotacion_compartido"])],
               ["Explotación no imputado", eur(r["explotacion_no_imputado"])], ["CENTRAL", eur(r["central_total"])], ["Seguridad Social", eur(r["ss_total"])]]
        dest = [[x["destino_nombre"], x["destino_tipo"], eur(x["importe"])] for x in d["por_destino"]]
        return [("Resumen de personal", ["Concepto", "Importe"], res),
                ("Coste por trabajador", ["Trabajador", "Ámbito", "Meses", "Salario", "Complementos", "Horas extra", "SS", "Coste total", "Imputado", "No imputado"], rows),
                ("Distribución entre destinos", ["Destino", "Tipo", "Importe"], dest)]
    if tipo == "emitidas":
        rows = [[f["numero"], fecha(f["fecha"]), f["cliente"] or "", f["nif"] or "",
                 (f"{f['tipo_factura']} rect. {f['rectifica']}" if f["rectifica"] else f["tipo_factura"] or "") + (" (ANULADA)" if f["estado"] == "anulada" else ""),
                 f["desglose"], eur(f["base"]), eur(f["cuota"]), eur(f["total"])] for f in d["filas"]]
        rows.append(["TOTAL", "", "", "", "", "", eur(d["totales"]["base"]), eur(d["totales"]["cuota"]), eur(d["totales"]["total"])])
        res = [[x["clave"], eur(x["base"]), eur(x["cuota"])] for x in d["por_tipo"]] + [["TOTAL", eur(d["totales"]["base"]), eur(d["totales"]["cuota"])]]
        return [("Libro registro de facturas emitidas", ["Número", "Fecha", "Cliente", "NIF", "Tipo", "Desglose IVA", "Base", "Cuota IVA", "Total"], rows),
                ("Resumen por tipo de IVA (anuladas excluidas)", ["Tipo", "Base imponible", "Cuota"], res)]
    if tipo == "recibidas":
        k = ("base", "cuota", "iva_deducible", "iva_no_deducible", "total")
        rows = [[fecha(g["fecha"]), g["justificante"] or "", g["proveedor"] or "", g["nif"] or "", g["concepto"] or "", g["tratamiento"], *money(k)(g)] for g in d["filas"]]
        rows.append(["TOTAL", "", "", "", "", "", *money(k)(d["totales"])])
        res = [[x["clave"], *money(k)(x)] for x in d["por_tipo"]] + [["TOTAL", *money(k)(d["totales"])]]
        return [("Libro registro de facturas recibidas", ["Fecha", "Nº factura", "Proveedor", "NIF", "Concepto", "IVA", "Base", "Cuota", "Deducible", "No deducible", "Total"], rows),
                ("Resumen por tipo de IVA", ["Tipo", "Base", "Cuota", "Deducible", "No deducible", "Total"], res)]
    if tipo == "iva":
        t = d["totales"]
        rows = [["IVA DEVENGADO (repercutido)", "", ""]] + [[f"Facturas emitidas al {x['clave']}", eur(x["base"]), eur(x["cuota"])] for x in d["repercutido"]]
        rows += [[f"Autorepercusión inversión sujeto pasivo ({x['tipo_iva']:g} %)", eur(x["base"]), eur(x["cuota"])] for x in d["isp_recibidas"]]
        rows += [["Total IVA devengado", "", eur(t["total_devengado"])], ["IVA DEDUCIBLE (soportado)", "", ""]]
        rows += [[f"Facturas recibidas {x['clave']}", eur(x["base"]), eur(x["cuota"])] for x in d["deducible"]]
        rows += [["Total IVA deducible", "", eur(t["deducible"])],
                 ["RESULTADO: " + ("A INGRESAR" if t["resultado"] > 0 else "A COMPENSAR / DEVOLVER" if t["resultado"] < 0 else "SIN CUOTA"), "", eur(t["resultado"])],
                 ["IVA soportado no deducible (es coste, no se recupera)", "", eur(t["no_deducible"])]]
        otras = [[x["clave"], eur(x["base"])] for x in d["otras_emitidas"]]
        mes = [[f"{m['mes'][5:]}/{m['mes'][:4]}", eur(m["repercutido"]), eur(m["deducible"]), eur(m["resultado"])] for m in d["por_mes"]]
        out = [("Liquidación de IVA del periodo", ["Concepto", "Base", "Cuota"], rows)]
        if otras:
            out.append(("Operaciones emitidas sin IVA repercutido", ["Tipo", "Base"], otras))
        return out + [("Detalle mensual", ["Mes", "Devengado", "Deducible", "Resultado"], mes)]
    raise HTTPException(400, "Tipo de informe no válido")


TITULOS = {"general": "Informe general de empresa", "trabajos": "Informe por trabajo", "lugares": "Informe por lugar de trabajo", "clientes": "Rentabilidad por cliente",
           "servicios": "Rentabilidad por tipo de servicio", "mensual": "Resumen mensual", "cobros": "Cobros pendientes y antigüedad", "personal": "Informe de costes de personal",
           "emitidas": "Libro de facturas emitidas", "recibidas": "Libro de facturas recibidas", "iva": "Resumen de IVA"}


def _xlsx(titulo, sub, sections) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Informe"
    ws.append([titulo])
    ws["A1"].font = Font(bold=True, size=14, color="1E3A5F")
    ws.append([sub])
    for name, headers, rows in sections:
        ws.append([])
        ws.append([name])
        ws.cell(ws.max_row, 1).font = Font(bold=True, size=12)
        ws.append(headers)
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor="EAEDF2")
        for r in rows:
            vals = []
            for v in r:
                if isinstance(v, str) and v.endswith(" €"):
                    try:
                        vals.append(float(v[:-2].replace(".", "").replace(",", ".")))
                        continue
                    except ValueError:
                        pass
                vals.append(v)
            ws.append(vals)
            for c in ws[ws.max_row]:
                if isinstance(c.value, float):
                    c.number_format = '#,##0.00 "€"'
                    c.alignment = Alignment(horizontal="right")
            if r and isinstance(r[0], str) and (r[0].startswith(("TOTAL", "Total", "RESULTADO", "IVA ")) or r[0][:2] in ("A.", "B.", "C.", "D.", "E.", "F.")):
                for c in ws[ws.max_row]:
                    c.font = Font(bold=True)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(48, max(12, max(len(str(c.value or "")) for c in col[2:]) + 2))
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _pdf(titulo, sub, sections, empresa) -> bytes:
    b = io.BytesIO()
    wide = any(len(h) > 4 for _, h, _ in sections)
    size = landscape(A4) if wide else A4
    doc = SimpleDocTemplate(b, pagesize=size, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm, title=titulo)
    st = ParagraphStyle("c", fontName="Helvetica", fontSize=7.5, leading=9)
    story = [Paragraph(f"<b>{empresa.get('nombre', '')}</b> · NIF {empresa.get('nif', '')}", ParagraphStyle("e", fontName="Helvetica", fontSize=9, textColor=colors.HexColor("#64748b"))),
             Paragraph(titulo, ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=colors.HexColor("#1e3a5f"))),
             Paragraph(sub, ParagraphStyle("s", fontName="Helvetica", fontSize=9, textColor=colors.HexColor("#64748b"))), Spacer(1, 4 * mm)]
    avail = size[0] - 24 * mm
    for name, headers, rows in sections:
        story += [Paragraph(f"<b>{name}</b>", ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=10, leading=13)), Spacer(1, 1.5 * mm)]
        data = [headers] + [[Paragraph(str(v), st) if i < 3 and not str(v).endswith("€") else v for i, v in enumerate(r)] for r in rows]
        tbl = Table(data, colWidths=[avail / len(headers)] * len(headers) if len(headers) > 2 else [avail * 0.7, avail * 0.3], repeatRows=1)
        style = [("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 7.5), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaedf2")),
                 ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#e2e8f0"))]
        for i, r in enumerate(rows, start=1):
            if isinstance(r[0], str) and (r[0].startswith(("TOTAL", "Total", "RESULTADO", "IVA ")) or r[0][:2] in ("A.", "B.", "C.", "D.", "E.", "F.")):
                style.append(("FONTNAME", (0, i), (-1, i), "Helvetica-Bold"))
        tbl.setStyle(TableStyle(style))
        story += [tbl, Spacer(1, 5 * mm)]
    story.append(Paragraph(f"Generado el {now_madrid().strftime('%d/%m/%Y %H:%M')}", st))
    doc.build(story)
    return b.getvalue()


@router.get("/export/{tipo}")
async def export(tipo: str, desde: str = "", hasta: str = "", formato: str = "pdf", user: dict = Depends(current_user)):
    if tipo == "cobros":
        d = await saldos(user)
        sub = f"Situación a {now_madrid().strftime('%d/%m/%Y')}"
    else:
        if tipo == "personal":
            if not sensitive(user):
                raise HTTPException(403, "No tiene permiso para ver datos salariales")
            d = await informe_personal(desde[:7], hasta[:7], user)
        else:
            fn = {"general": inf_general, "trabajos": inf_trabajos, "lugares": inf_lugares, "clientes": inf_clientes, "servicios": inf_servicios, "mensual": inf_mensual,
                  "emitidas": inf_emitidas, "recibidas": inf_recibidas, "iva": inf_iva}.get(tipo)
            if not fn:
                raise HTTPException(400, "Tipo de informe no válido")
            d = await fn(desde, hasta, user=user) if tipo != "trabajos" else await fn(desde, hasta, "", user)
        sub = f"Periodo: {fecha(desde)} – {fecha(hasta)}"
    sections = _sections(tipo, d)
    titulo = TITULOS[tipo]
    name = f"{tipo}_{desde or 'actual'}_{hasta}".strip("_")
    if formato == "xlsx":
        return Response(_xlsx(titulo, sub, sections), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
    emp = await db.empresa.find_one({"id": "empresa"}, {"_id": 0}) or {}
    return Response(_pdf(titulo, sub, sections, emp), media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}.pdf"'})
