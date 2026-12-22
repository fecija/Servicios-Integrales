import hashlib
import json
from datetime import datetime
from urllib.parse import urlencode
from core import db, new_id, now_madrid, now_iso

QR_BASE = "https://www2.agenciatributaria.gob.es/wlpl/TIKE-CONT/ValidarQR"


def fmt_fecha(iso: str) -> str:
    d = datetime.fromisoformat(iso[:10])
    return d.strftime("%d-%m-%Y")


def fmt_imp(x: float) -> str:
    return f"{x:.2f}"


def huella_alta(r: dict) -> str:
    s = (f"IDEmisorFactura={r['IDEmisorFactura']}&NumSerieFactura={r['NumSerieFactura']}"
         f"&FechaExpedicionFactura={r['FechaExpedicionFactura']}&TipoFactura={r['TipoFactura']}"
         f"&CuotaTotal={r['CuotaTotal']}&ImporteTotal={r['ImporteTotal']}&Huella={r['HuellaAnterior']}"
         f"&FechaHoraHusoGenRegistro={r['FechaHoraHusoGenRegistro']}")
    return hashlib.sha256(s.encode("utf-8")).hexdigest().upper()


def huella_anulacion(r: dict) -> str:
    s = (f"IDEmisorFacturaAnulada={r['IDEmisorFactura']}&NumSerieFacturaAnulada={r['NumSerieFactura']}"
         f"&FechaExpedicionFacturaAnulada={r['FechaExpedicionFactura']}&Huella={r['HuellaAnterior']}"
         f"&FechaHoraHusoGenRegistro={r['FechaHoraHusoGenRegistro']}")
    return hashlib.sha256(s.encode("utf-8")).hexdigest().upper()


def qr_url(nif: str, numero: str, fecha_iso: str, total: float) -> str:
    return QR_BASE + "?" + urlencode({"nif": nif, "numserie": numero, "fecha": fmt_fecha(fecha_iso), "importe": fmt_imp(total)})


async def _ultimo_registro():
    return await db.registros_facturacion.find_one({}, {"_id": 0}, sort=[("secuencia", -1)])


async def crear_registro(tipo_registro: str, factura: dict, empresa: dict, user: dict) -> dict:
    prev = await _ultimo_registro()
    r = {
        "id": new_id(), "secuencia": (prev["secuencia"] + 1) if prev else 1, "tipo_registro": tipo_registro,
        "factura_id": factura["id"], "IDEmisorFactura": empresa["nif"], "NombreRazonEmisor": empresa["nombre"],
        "NumSerieFactura": factura["numero"], "FechaExpedicionFactura": fmt_fecha(factura["fecha"]),
        "TipoFactura": factura["tipo_factura"], "TipoRectificativa": factura.get("tipo_rectificativa"),
        "CuotaTotal": fmt_imp(factura["cuota_iva"]), "ImporteTotal": fmt_imp(factura["total"]),
        "HuellaAnterior": prev["Huella"] if prev else "", "PrimerRegistro": "S" if not prev else "N",
        "FechaHoraHusoGenRegistro": now_madrid().isoformat(),
        "SistemaInformatico": {"Nombre": empresa.get("sif_nombre"), "IdSistemaInformatico": empresa.get("sif_id"),
                               "Version": empresa.get("sif_version"), "NumeroInstalacion": empresa.get("sif_instalacion")},
        "modalidad": empresa.get("modalidad_sif", "VERIFACTU"), "estado_envio": "pendiente",
        "usuario": user.get("username"), "creado": now_iso(),
    }
    if tipo_registro == "alta":
        r["Desglose"] = factura["desglose_iva"]
        r["Huella"] = huella_alta(r)
    else:
        r["Huella"] = huella_anulacion(r)
    await db.registros_facturacion.insert_one(dict(r))
    await log_evento("registro_" + tipo_registro, f"{factura['numero']} huella {r['Huella'][:16]}…", user)
    return r


async def log_evento(tipo: str, detalle: str, user: dict | None):
    prev = await db.eventos_sif.find_one({}, {"_id": 0}, sort=[("secuencia", -1)])
    ev = {"id": new_id(), "secuencia": (prev["secuencia"] + 1) if prev else 1, "tipo": tipo, "detalle": detalle,
          "usuario": (user or {}).get("username", "sistema"), "fecha": now_madrid().isoformat(),
          "huella_anterior": prev["huella"] if prev else ""}
    ev["huella"] = hashlib.sha256(json.dumps([ev["secuencia"], tipo, detalle, ev["usuario"], ev["fecha"], ev["huella_anterior"]]).encode()).hexdigest().upper()
    await db.eventos_sif.insert_one(dict(ev))


async def verificar_cadena() -> dict:
    regs = await db.registros_facturacion.find({}, {"_id": 0}).sort("secuencia", 1).to_list(None)
    prev_h, errores = "", []
    for i, r in enumerate(regs, start=1):
        calc = huella_alta(r) if r["tipo_registro"] == "alta" else huella_anulacion(r)
        if r["secuencia"] != i:
            errores.append(f"Secuencia rota en registro {r['secuencia']}")
        if r["HuellaAnterior"] != prev_h:
            errores.append(f"Encadenamiento roto en {r['NumSerieFactura']}")
        if calc != r["Huella"]:
            errores.append(f"Huella alterada en {r['NumSerieFactura']}")
        prev_h = r["Huella"]
    evs = await db.eventos_sif.find({}, {"_id": 0}).sort("secuencia", 1).to_list(None)
    prev_e = ""
    for e in evs:
        calc = hashlib.sha256(json.dumps([e["secuencia"], e["tipo"], e["detalle"], e["usuario"], e["fecha"], e["huella_anterior"]]).encode()).hexdigest().upper()
        if e["huella_anterior"] != prev_e or calc != e["huella"]:
            errores.append(f"Registro de eventos alterado en secuencia {e['secuencia']}")
        prev_e = e["huella"]
    return {"registros": len(regs), "eventos": len(evs), "integra": not errores, "errores": errores}
