import os
import uuid
import hashlib
from pathlib import Path
from datetime import datetime, timezone, date
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Header
from motor.motor_asyncio import AsyncIOMotorClient
import jwt
import bcrypt

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = client[os.environ["DB_NAME"]]
DATA_DIR = Path(os.environ["DATA_DIR"])
JWT_SECRET = os.environ["JWT_SECRET"]
TZ = ZoneInfo("Europe/Madrid")
(DATA_DIR / "backups").mkdir(parents=True, exist_ok=True)

ROLES = ("admin", "editor", "consulta")


def new_id() -> str:
    return str(uuid.uuid4())


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def now_madrid() -> datetime:
    return datetime.now(TZ).replace(microsecond=0)


def today_date() -> date:
    return datetime.now(TZ).date()


def today() -> str:
    return today_date().isoformat()


def r2(x) -> float:
    return round(float(x or 0) + 1e-9, 2)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def check_password(pw: str, hashed: str) -> bool:
    return bcrypt.checkpw(pw.encode(), hashed.encode())


def make_token(user: dict) -> str:
    exp = datetime.now(timezone.utc).timestamp() + 12 * 3600
    return jwt.encode({"sub": user["id"], "exp": int(exp)}, JWT_SECRET, algorithm="HS256")


async def current_user(authorization: str = Header(None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "No autenticado")
    try:
        payload = jwt.decode(authorization[7:], JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Sesión caducada")
    user = await db.usuarios.find_one({"id": payload["sub"], "activo": True}, {"_id": 0, "password": 0})
    if not user:
        raise HTTPException(401, "Usuario no válido")
    return user


async def can_write(user: dict = Depends(current_user)) -> dict:
    if user["rol"] not in ("admin", "editor"):
        raise HTTPException(403, "Su perfil es de solo consulta")
    return user


async def is_admin(user: dict = Depends(current_user)) -> dict:
    if user["rol"] != "admin":
        raise HTTPException(403, "Solo el administrador puede realizar esta acción")
    return user


async def audit(user: dict, accion: str, entidad: str, entidad_id: str = "", detalle: str = ""):
    await db.auditoria.insert_one({
        "id": new_id(), "fecha": now_iso(), "usuario": user.get("username", "sistema") if user else "sistema",
        "accion": accion, "entidad": entidad, "entidad_id": entidad_id, "detalle": detalle,
    })


async def next_number(tipo: str, serie_codigo: str | None = None) -> tuple[str, str]:
    q = {"tipo": tipo, "activa": True}
    if serie_codigo:
        q = {"tipo": tipo, "codigo": serie_codigo}
    serie = await db.series.find_one(q, {"_id": 0}, sort=[("predeterminada", -1)])
    if not serie:
        raise HTTPException(400, f"No hay ninguna serie configurada para {tipo}")
    year = today_date().year
    if serie.get("anio") != year:
        await db.series.update_one({"id": serie["id"], "anio": serie.get("anio")}, {"$set": {"anio": year, "siguiente": 1}})
    s = await db.series.find_one_and_update({"id": serie["id"]}, {"$inc": {"siguiente": 1}}, projection={"_id": 0})
    numero = f"{serie['prefijo']}{year}-{s['siguiente']:04d}"
    return numero, serie["codigo"]


def clean(doc: dict | None) -> dict | None:
    if doc:
        doc.pop("_id", None)
    return doc


def calc_lineas(lineas: list[dict]) -> dict:
    out, groups = [], {}
    for ln in lineas:
        cant = float(ln.get("cantidad") or 0)
        precio = float(ln.get("precio") or 0)
        dto = float(ln.get("descuento") or 0)
        trat = ln.get("tratamiento_iva") or "sujeto"
        tipo = float(ln.get("tipo_iva") or 0) if trat == "sujeto" else 0.0
        importe = r2(cant * precio * (1 - dto / 100))
        item = {**ln, "cantidad": cant, "precio": precio, "descuento": dto, "tratamiento_iva": trat,
                "tipo_iva": tipo, "importe": importe}
        out.append(item)
        key = (trat, tipo, ln.get("causa_exencion") or "")
        groups[key] = r2(groups.get(key, 0) + importe)
    desglose = []
    for (trat, tipo, causa), base in groups.items():
        cuota = r2(base * tipo / 100) if trat == "sujeto" else 0.0
        desglose.append({"tratamiento_iva": trat, "tipo_iva": tipo, "causa_exencion": causa, "base": base, "cuota": cuota})
    base = r2(sum(d["base"] for d in desglose))
    cuota = r2(sum(d["cuota"] for d in desglose))
    return {"lineas": out, "desglose_iva": desglose, "base_imponible": base, "cuota_iva": cuota, "total": r2(base + cuota)}
