import io
import os
import re
import json
import tempfile
from datetime import date
from urllib.parse import urlparse, parse_qs
from fastapi import APIRouter, Depends, HTTPException, Body, UploadFile, File
from bson import Binary
from core import db, new_id, now_iso, current_user, can_write, is_admin, audit, r2

router = APIRouter(prefix="/api")

TIPOS = {"application/pdf", "image/jpeg", "image/png", "image/webp"}
NIF_RX = re.compile(r"\b([ABCDEFGHJKLMNPQRSUVW]\d{7}[0-9A-J]|\d{8}[A-Z]|[XYZ]\d{7}[A-Z])\b")
FECHA_RX = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})\b")
IMPORTE_RX = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+,\d{2}|\d+,\d{2}|\d{1,3}(?:,\d{3})+\.\d{2}|\d+\.\d{2})(?![\d])")
NUM_RX = re.compile(r"(n[ºo°]\.?[ \t]*(?:de[ \t]*)?factura|factura[ \t]*n[ºo°]\.?|n[uú]mero[ \t]*(?:de[ \t]*)?factura|factura|fra\.)[ \t]*[:#]?[ \t]*([A-Z0-9][A-Z0-9\-/\.]{1,24})", re.I)
IVA_RX = re.compile(r"(?:iva|i\.v\.a\.?)[^\n%]{0,20}?(21|10|5|4|0)(?:[.,]0+)?\s*%|(21|10|5|4)(?:[.,]0+)?\s*%\s*(?:de\s*)?(?:iva|i\.v\.a)", re.I)
PROMPT = """Eres un asistente contable español. Extrae los datos de esta factura de proveedor (recibida).
Devuelve SOLO un objeto JSON, sin texto adicional, con estas claves:
{"proveedor_nombre": str|null, "proveedor_nif": str|null, "proveedor_direccion": str|null, "numero_factura": str|null,
 "fecha": "AAAA-MM-DD"|null, "total": number|null, "concepto": str|null,
 "desglose": [{"tipo_iva": number, "base": number, "cuota": number}], "exenta": bool}
El proveedor es quien emite la factura, NO el cliente (el cliente es %s, NIF %s). Importes en euros con punto decimal.
"concepto" es un resumen breve (máx. 60 caracteres) de lo facturado. Si un dato no aparece claramente en el documento, usa null: NUNCA inventes datos."""


def _num(s: str) -> float:
    s = s.strip()
    if re.match(r"^\d{1,3}(,\d{3})+\.\d{2}$", s):
        s = s.replace(",", "")
    elif "," in s:
        s = s.replace(".", "").replace(",", ".")
    return float(s)


def _fecha(d: str, m: str, y: str) -> str | None:
    try:
        y = int(y) + (2000 if len(y) == 2 else 0)
        return date(y, int(m), int(d)).isoformat()
    except ValueError:
        return None


def _nif(s: str | None) -> str | None:
    return re.sub(r"[\s\-.]", "", s).upper() if s else None


def leer_qr_url(url: str) -> dict | None:
    u = urlparse(url)
    if "agenciatributaria" not in u.netloc:
        return None
    q = {k.lower(): v[0] for k, v in parse_qs(u.query).items()}
    if not q.get("nif") or not q.get("importe"):
        return None
    f = re.match(r"(\d{2})-(\d{2})-(\d{4})", q.get("fecha", ""))
    return {"proveedor_nif": _nif(q["nif"]), "numero_factura": q.get("numserie"), "fecha": _fecha(*f.groups()) if f else None,
            "total": r2(float(q["importe"]))}


def _qr_imagen(content: bytes) -> dict | None:
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    img = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return None
    det = cv2.QRCodeDetector()
    for escala in (1.0, 0.5, 2.0):
        im = img if escala == 1.0 else cv2.resize(img, None, fx=escala, fy=escala)
        try:
            ok, textos, _, _ = det.detectAndDecodeMulti(im)
        except cv2.error:
            ok, textos = False, []
        for t in (textos if ok else []):
            if t and (d := leer_qr_url(t)):
                return d
    return None


def _texto_pdf(content: bytes) -> tuple[str, list[bytes]]:
    from pypdf import PdfReader
    rd = PdfReader(io.BytesIO(content))
    textos, imagenes = [], []
    for page in rd.pages[:4]:
        textos.append(page.extract_text() or "")
        try:
            imagenes += [im.data for im in page.images][:6]
        except Exception:
            pass
    return "\n".join(textos), imagenes


def analizar_texto(texto: str, nif_propio: str, nombre_propio: str) -> dict:
    out = {}
    plano = texto.replace("\xa0", " ")
    url = re.search(r"https://\S*agenciatributaria\S+", plano)
    if url and (q := leer_qr_url(url.group(0))):
        out.update(q)
    up = re.sub(r"(?<=\d)\.(?=\d{3})", "", plano.upper())
    up = re.sub(r"\b([A-Z])[\s\-](?=\d{7,8}[0-9A-Z]?\b)", r"\1", up)
    up = re.sub(r"\b(\d{8})[\s\-]([A-Z])\b", r"\1\2", up)
    nifs = [n for n in NIF_RX.findall(up) if n != nif_propio]
    if nifs and not out.get("proveedor_nif"):
        out["proveedor_nif"] = nifs[0]
    lineas = [l.strip() for l in plano.splitlines() if l.strip()]
    for l in lineas[:12]:
        if len(l) > 3 and re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3}", l) and (not nombre_propio or nombre_propio.lower()[:10] not in l.lower()) \
                and not re.search(r"factura|fecha|cliente|nif|cif|tel|www|@", l, re.I):
            out["proveedor_nombre"] = l[:80]
            break
    if not out.get("numero_factura"):
        cand = []
        for l in lineas:
            if re.search(r"total|base|iva", l, re.I):
                continue
            for m in NUM_RX.finditer(l):
                if re.search(r"\d", m.group(2)):
                    cand.append((0 if re.search(r"n[ºo°uú]", m.group(1), re.I) else 1, m.group(2).rstrip(".")))
        if cand:
            out["numero_factura"] = sorted(cand, key=lambda x: x[0])[0][1]
    if not out.get("fecha"):
        cand = []
        for l in lineas:
            for m in FECHA_RX.finditer(l):
                if (f := _fecha(*m.groups())):
                    cand.append((0 if re.search(r"fecha|emisi|expedi", l, re.I) else 1, f))
        if cand:
            out["fecha"] = sorted(cand, key=lambda x: x[0])[0][1]
    if not out.get("total"):
        mejores = []
        for l in lineas:
            if re.search(r"total", l, re.I) and not re.search(r"sub\s*total|total\s*base|base\s*imponible|total\s*iva|total\s*cuota", l, re.I):
                imps = [_num(x) for x in IMPORTE_RX.findall(l)]
                if imps:
                    prio = 0 if re.search(r"total\s*(a\s*pagar|factura|€|eur)", l, re.I) else 1
                    mejores.append((prio, -imps[-1], imps[-1]))
        if mejores:
            out["total"] = r2(sorted(mejores)[0][2])
    tipos = sorted({int(a or b) for a, b in IVA_RX.findall(plano)}, reverse=True)
    if tipos:
        out["tipos_iva"] = tipos
    return out


def _completo(d: dict) -> bool:
    return bool(d.get("total") and d.get("fecha") and (d.get("numero_factura") or d.get("proveedor_nif")))


async def _ia_config() -> dict:
    c = await db.config_ia.find_one({"id": "ia"}, {"_id": 0}) or {}
    clave = os.environ.get("EMERGENT_LLM_KEY") or c.get("clave")
    try:
        import emergentintegrations  # noqa: F401
        lib = True
    except ImportError:
        lib = False
    return {"activa": c.get("activa", True), "clave": clave, "origen": "entorno" if os.environ.get("EMERGENT_LLM_KEY") else ("configuracion" if c.get("clave") else None), "libreria": lib}


def _redimensionar(content: bytes) -> bytes:
    from PIL import Image
    im = Image.open(io.BytesIO(content)).convert("RGB")
    im.thumbnail((2048, 2048))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


async def leer_ia(content: bytes, ctype: str, clave: str, emp: dict) -> dict:
    import base64
    from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent, FileContentWithMimeType
    prompt = PROMPT % (emp.get("nombre") or "-", emp.get("nif") or "-")
    chat = LlmChat(api_key=clave, session_id=new_id(), system_message="Extraes datos de facturas y respondes solo JSON.").with_model("gemini", "gemini-3-flash-preview")
    tmp = None
    try:
        if ctype == "application/pdf":
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as f:
                f.write(content)
                tmp = f.name
            msg = UserMessage(text=prompt, file_contents=[FileContentWithMimeType(mime_type="application/pdf", file_path=tmp)])
        else:
            msg = UserMessage(text=prompt, file_contents=[ImageContent(image_base64=base64.b64encode(_redimensionar(content)).decode())])
        txt = await chat.send_message(msg)
    finally:
        if tmp:
            os.unlink(tmp)
    m = re.search(r"\{.*\}", txt or "", re.S)
    if not m:
        raise ValueError("Respuesta sin datos")
    d = json.loads(m.group(0))
    out = {k: d.get(k) for k in ("proveedor_nombre", "proveedor_nif", "proveedor_direccion", "numero_factura", "fecha", "concepto")}
    out["proveedor_nif"] = _nif(out["proveedor_nif"])
    try:
        out["total"] = r2(float(d["total"])) if d.get("total") is not None else None
    except (TypeError, ValueError):
        out["total"] = None
    out["desglose"] = [{"tipo_iva": float(x.get("tipo_iva") or 0), "base": r2(x.get("base")), "cuota": r2(x.get("cuota"))} for x in (d.get("desglose") or []) if isinstance(x, dict)]
    out["exenta"] = bool(d.get("exenta"))
    if out["fecha"] and not re.match(r"^\d{4}-\d{2}-\d{2}$", str(out["fecha"])):
        out["fecha"] = None
    return out


@router.post("/gastos/leer-factura")
async def leer_factura(file: UploadFile = File(...), user: dict = Depends(can_write)):
    content = await file.read()
    ctype = (file.content_type or "").lower()
    if ctype not in TIPOS:
        raise HTTPException(400, "Formato no admitido. Use PDF, JPG, PNG o WEBP (las fotos HEIC del iPhone conviértalas a JPG).")
    if len(content) > 12_000_000:
        raise HTTPException(400, "El archivo no puede superar 12 MB")
    emp = await db.empresa.find_one({"id": "empresa"}, {"_id": 0}) or {}
    nif_propio = _nif(emp.get("nif")) or ""
    datos, origen, avisos = {}, "ninguno", []
    try:
        if ctype == "application/pdf":
            texto, imagenes = _texto_pdf(content)
            datos = analizar_texto(texto, nif_propio, emp.get("nombre") or "")
            if not datos.get("numero_factura") or not datos.get("total"):
                for im in imagenes:
                    if (q := _qr_imagen(im)):
                        datos.update({k: v for k, v in q.items() if v})
                        datos["qr"] = True
                        break
            origen = "qr" if datos.get("qr") or (texto and "agenciatributaria" in texto and datos.get("total")) else ("texto" if texto.strip() else "ninguno")
        else:
            if (q := _qr_imagen(content)):
                datos, origen = {**q, "qr": True}, "qr"
    except Exception:
        avisos.append("No se pudo analizar el archivo en el ordenador.")
    prov_qr = await db.proveedores.find_one({"nif": datos.get("proveedor_nif")}) if datos.get("proveedor_nif") else None
    falta_nombre = not datos.get("proveedor_nombre") and not prov_qr and not datos.get("qr")
    if not _completo(datos) or falta_nombre:
        cfg = await _ia_config()
        if not cfg["activa"]:
            avisos.append("La lectura con IA está desactivada en Configuración.")
        elif not cfg["clave"] or not cfg["libreria"]:
            avisos.append("La lectura con IA no está configurada en este equipo: complete los datos que falten.")
        else:
            try:
                ia = await leer_ia(content, ctype, cfg["clave"], emp)
                if datos.get("qr"):
                    ia.update({k: v for k, v in datos.items() if v and k in ("proveedor_nif", "numero_factura", "fecha", "total")})
                datos = {**datos, **{k: v for k, v in ia.items() if v not in (None, "", [])}}
                origen = "qr+ia" if origen == "qr" else "ia"
            except Exception as e:
                msg = str(e)
                if "budget" in msg.lower() or "402" in msg:
                    avisos.append("Saldo de IA agotado: recargue el saldo de su clave universal.")
                else:
                    avisos.append("Sin conexión o error en la lectura con IA: complete los datos que falten.")
    if not datos.get("desglose") and datos.get("tipos_iva"):
        datos["desglose"] = [{"tipo_iva": float(t), "base": None, "cuota": None} for t in datos["tipos_iva"]]
    datos.pop("tipos_iva", None)
    if datos.get("proveedor_nif") == nif_propio:
        datos["proveedor_nif"] = None
    prov = await db.proveedores.find_one({"nif": datos["proveedor_nif"]}, {"_id": 0, "id": 1, "nombre": 1}) if datos.get("proveedor_nif") else None
    if prov:
        datos["proveedor_id"], datos["proveedor_nombre_registrado"] = prov["id"], prov["nombre"]
    if datos.get("numero_factura"):
        f = {"numero_justificante": datos["numero_factura"], "anulado": {"$ne": True}}
        f.update({"proveedor_id": prov["id"]} if prov else {"proveedor_nombre": datos.get("proveedor_nombre") or "__"})
        dup = await db.gastos.find_one(f, {"_id": 0, "fecha": 1, "total": 1})
        if dup:
            avisos.append(f"Ya existe un gasto con este proveedor y número de factura ({dup['fecha']}, {dup['total']:.2f} €). Compruebe que no la registra dos veces.")
    if len(datos.get("desglose") or []) > 1:
        avisos.append("La factura tiene varios tipos de IVA: puede registrarla como un gasto por cada tipo.")
    aid = new_id()
    await db.archivos.insert_one({"id": aid, "tipo": "adjunto_gasto", "gasto_id": None, "pendiente": True, "nombre": file.filename,
                                  "content_type": ctype, "data": Binary(content), "creado": now_iso()})
    await audit(user, "lectura_factura", "gasto", aid, f"{file.filename}: origen {origen}")
    return {"archivo_id": aid, "nombre": file.filename, "tamano": len(content), "origen": origen, "datos": datos, "avisos": avisos}


@router.delete("/gastos/leer-factura/{aid}")
async def descartar_lectura(aid: str, user: dict = Depends(can_write)):
    await db.archivos.delete_one({"id": aid, "pendiente": True, "gasto_id": None})
    return {"ok": True}


async def vincular_archivo(aid: str, gid: str):
    a = await db.archivos.find_one({"id": aid, "tipo": "adjunto_gasto"}, {"_id": 0, "id": 1, "nombre": 1, "data": 1, "gasto_id": 1})
    if not a:
        return
    if not a.get("gasto_id"):
        await db.archivos.update_one({"id": aid}, {"$set": {"gasto_id": gid, "pendiente": False}})
    await db.gastos.update_one({"id": gid}, {"$push": {"adjuntos": {"id": aid, "nombre": a["nombre"], "tamano": len(a["data"])}}})


@router.get("/lectura/config")
async def get_config(user: dict = Depends(is_admin)):
    c = await _ia_config()
    return {"activa": c["activa"], "clave_configurada": bool(c["clave"]), "origen_clave": c["origen"], "libreria": c["libreria"]}


@router.put("/lectura/config")
async def put_config(data: dict = Body(...), user: dict = Depends(is_admin)):
    upd = {"activa": bool(data.get("activa", True))}
    if data.get("borrar_clave"):
        upd["clave"] = None
    elif (data.get("clave") or "").strip():
        upd["clave"] = data["clave"].strip()
    await db.config_ia.update_one({"id": "ia"}, {"$set": upd}, upsert=True)
    await audit(user, "modificacion", "configuracion", "lectura_ia", f"activa={upd['activa']}" + ("; clave actualizada" if "clave" in upd else ""))
    return await get_config(user)
