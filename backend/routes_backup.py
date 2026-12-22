import io
import json
import asyncio
import hashlib
import logging
import zipfile
from pathlib import Path
from datetime import datetime, timezone
from bson import json_util
from fastapi import APIRouter, Depends, HTTPException, Body
from core import db, new_id, now_iso, is_admin, audit, DATA_DIR
from verifactu import log_evento

router = APIRouter(prefix="/api/backups")
log = logging.getLogger("backups")
EXCLUDE = {"copias"}


async def backup_dir() -> Path:
    emp = await db.empresa.find_one({"id": "empresa"}) or {}
    p = Path(emp.get("backup_dir") or DATA_DIR / "backups")
    p.mkdir(parents=True, exist_ok=True)
    return p


async def create_backup(tipo: str, user: dict | None, nota: str = "") -> dict:
    folder = await backup_dir()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"copia_{stamp}_{tipo}.zip"
    manifest = {"app": "Gestion Integral", "creado": now_iso(), "tipo": tipo, "colecciones": {}, "hashes": {}}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for coll in sorted(await db.list_collection_names()):
            if coll in EXCLUDE:
                continue
            docs = await db[coll].find({}).to_list(None)
            data = json_util.dumps(docs).encode()
            z.writestr(f"db/{coll}.json", data)
            manifest["colecciones"][coll] = len(docs)
            manifest["hashes"][f"db/{coll}.json"] = hashlib.sha256(data).hexdigest()
        z.writestr("manifest.json", json.dumps(manifest, indent=1))
    raw = buf.getvalue()
    (folder / name).write_bytes(raw)
    rec = {"id": new_id(), "archivo": name, "carpeta": str(folder), "tipo": tipo, "nota": nota, "creado": manifest["creado"],
           "tamano": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "usuario": (user or {}).get("username", "sistema"),
           "facturas": manifest["colecciones"].get("facturas", 0)}
    await db.copias.insert_one(dict(rec))
    await log_evento("copia_seguridad", f"{tipo}: {name}", user)
    if tipo == "automatica":
        await _retencion()
    return rec


async def _retencion():
    emp = await db.empresa.find_one({"id": "empresa"}) or {}
    keep = int(emp.get("backup_retener") or 30)
    autos = await db.copias.find({"tipo": "automatica", "eliminada": {"$ne": True}}).sort("creado", -1).to_list(None)
    for c in autos[keep:]:
        Path(c["carpeta"], c["archivo"]).unlink(missing_ok=True)
        await db.copias.update_one({"id": c["id"]}, {"$set": {"eliminada": True}})


def verify_zip(path: Path) -> dict:
    if not path.exists():
        return {"ok": False, "errores": ["El archivo no existe en la carpeta"]}
    errores = []
    try:
        with zipfile.ZipFile(path) as z:
            manifest = json.loads(z.read("manifest.json"))
            for fname, h in manifest["hashes"].items():
                if hashlib.sha256(z.read(fname)).hexdigest() != h:
                    errores.append(f"Contenido alterado: {fname}")
    except Exception as e:
        return {"ok": False, "errores": [f"Copia dañada o ilegible: {e}"]}
    return {"ok": not errores, "errores": errores, "colecciones": manifest["colecciones"], "creado": manifest["creado"]}


@router.get("")
async def list_backups(user: dict = Depends(is_admin)):
    items = await db.copias.find({"eliminada": {"$ne": True}}, {"_id": 0}).sort("creado", -1).to_list(1000)
    return {"carpeta": str(await backup_dir()), "copias": items}


@router.post("")
async def manual_backup(data: dict = Body(default={}), user: dict = Depends(is_admin)):
    rec = await create_backup(data.get("tipo") if data.get("tipo") == "pre_actualizacion" else "manual", user, data.get("nota", ""))
    await audit(user, "copia", "sistema", rec["id"], rec["archivo"])
    return rec


@router.post("/{bid}/verificar")
async def verify(bid: str, user: dict = Depends(is_admin)):
    c = await db.copias.find_one({"id": bid}, {"_id": 0})
    if not c:
        raise HTTPException(404, "No encontrada")
    res = verify_zip(Path(c["carpeta"], c["archivo"]))
    await db.copias.update_one({"id": bid}, {"$set": {"verificada": now_iso(), "verificacion_ok": res["ok"]}})
    return res


@router.get("/{bid}/impacto")
async def impacto(bid: str, user: dict = Depends(is_admin)):
    c = await db.copias.find_one({"id": bid}, {"_id": 0})
    if not c:
        raise HTTPException(404, "No encontrada")
    posteriores = await db.facturas.find({"estado": {"$ne": "borrador"}, "emitida_en": {"$gt": c["creado"]}}, {"_id": 0, "numero": 1}).to_list(1000)
    return {"facturas_posteriores": [f["numero"] for f in posteriores]}


@router.post("/{bid}/restaurar")
async def restore(bid: str, data: dict = Body(...), user: dict = Depends(is_admin)):
    c = await db.copias.find_one({"id": bid}, {"_id": 0})
    if not c:
        raise HTTPException(404, "No encontrada")
    if data.get("confirmacion") != "RESTAURAR":
        raise HTTPException(400, "Escriba RESTAURAR para confirmar")
    path = Path(c["carpeta"], c["archivo"])
    res = verify_zip(path)
    if not res["ok"]:
        raise HTTPException(400, "La copia no supera la verificación de integridad: " + "; ".join(res["errores"]))
    previa = await create_backup("pre_restauracion", user, f"Antes de restaurar {c['archivo']}")
    await restore_zip(path, res, user)
    await log_evento("restauracion_copia", f"Restaurada {c['archivo']} (copia previa {previa['archivo']})", user)
    await audit(user, "restauracion", "sistema", bid, c["archivo"])
    return {"ok": True, "copia_previa": previa["archivo"]}


async def restore_zip(path: Path, res: dict, user: dict | None):
    with zipfile.ZipFile(path) as z:
        for coll in res["colecciones"]:
            docs = json_util.loads(z.read(f"db/{coll}.json"))
            await db[coll].delete_many({})
            if docs:
                await db[coll].insert_many(docs)


async def auto_backup_loop():
    while True:
        try:
            if await db.usuarios.count_documents({}):
                last = await db.copias.find_one({"tipo": {"$in": ["automatica", "manual"]}}, sort=[("creado", -1)])
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(last["creado"])).total_seconds() if last else 1e9
                if age > 24 * 3600:
                    await create_backup("automatica", None)
        except Exception as e:
            log.error("Copia automática fallida: %s", e)
        await asyncio.sleep(1800)
