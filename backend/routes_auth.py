from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from core import db, new_id, now_iso, hash_password, check_password, make_token, current_user, is_admin, audit, ROLES
from verifactu import log_evento

router = APIRouter(prefix="/api/auth")


class SetupIn(BaseModel):
    username: str
    nombre: str
    password: str
    empresa_nombre: str = ""
    empresa_nif: str = ""


class LoginIn(BaseModel):
    username: str
    password: str


class UserIn(BaseModel):
    username: str
    nombre: str
    rol: str
    password: str | None = None
    activo: bool = True
    ver_datos_sensibles: bool = False


class PasswordIn(BaseModel):
    actual: str
    nueva: str


DEFAULT_SERIES = [
    {"codigo": "P", "tipo": "presupuesto", "prefijo": "P", "descripcion": "Presupuestos"},
    {"codigo": "F", "tipo": "factura", "prefijo": "F", "descripcion": "Facturas ordinarias"},
    {"codigo": "R", "tipo": "rectificativa", "prefijo": "R", "descripcion": "Facturas rectificativas"},
    {"codigo": "T", "tipo": "trabajo", "prefijo": "T", "descripcion": "Trabajos y obras"},
    {"codigo": "C", "tipo": "contrato", "prefijo": "C", "descripcion": "Contratos recurrentes"},
]


@router.get("/status")
async def status():
    return {"needs_setup": await db.usuarios.count_documents({}) == 0}


@router.post("/setup")
async def setup(data: SetupIn):
    if await db.usuarios.count_documents({}) > 0:
        raise HTTPException(400, "La aplicación ya está configurada")
    if len(data.password) < 8:
        raise HTTPException(400, "La contraseña debe tener al menos 8 caracteres")
    user = {"id": new_id(), "username": data.username.strip().lower(), "nombre": data.nombre, "rol": "admin",
            "activo": True, "ver_datos_sensibles": True, "password": hash_password(data.password), "creado": now_iso()}
    await db.usuarios.insert_one(user)
    if not await db.empresa.find_one({"id": "empresa"}):
        await db.empresa.insert_one({
            "id": "empresa", "nombre": data.empresa_nombre, "nif": data.empresa_nif.upper(),
            "tipos_iva": [21, 10, 4, 0], "ss_porcentaje": 31.5, "dias_vencimiento": 30,
            "modalidad_sif": "VERIFACTU", "sif_nombre": "Gestión Integral", "sif_version": "1.0.0",
            "sif_id": "GI", "sif_instalacion": new_id()[:8].upper(), "backup_dir": "", "backup_retener": 30,
        })
    for s in DEFAULT_SERIES:
        if not await db.series.find_one({"codigo": s["codigo"]}):
            await db.series.insert_one({**s, "id": new_id(), "anio": None, "siguiente": 1, "activa": True, "predeterminada": True})
    await audit(user, "alta", "usuario", user["id"], "Configuración inicial y administrador")
    await log_evento("inicio_sistema", "Instalación inicial del sistema informático de facturación", user)
    return {"token": make_token(user), "user": {k: v for k, v in user.items() if k not in ("password", "_id")}}


@router.post("/login")
async def login(data: LoginIn):
    user = await db.usuarios.find_one({"username": data.username.strip().lower(), "activo": True}, {"_id": 0})
    if not user or not check_password(data.password, user["password"]):
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    user.pop("password")
    await audit(user, "login", "usuario", user["id"])
    return {"token": make_token(user), "user": user}


@router.get("/me")
async def me(user: dict = Depends(current_user)):
    return user


@router.post("/password")
async def change_password(data: PasswordIn, user: dict = Depends(current_user)):
    full = await db.usuarios.find_one({"id": user["id"]})
    if not check_password(data.actual, full["password"]):
        raise HTTPException(400, "La contraseña actual no es correcta")
    if len(data.nueva) < 8:
        raise HTTPException(400, "La contraseña debe tener al menos 8 caracteres")
    await db.usuarios.update_one({"id": user["id"]}, {"$set": {"password": hash_password(data.nueva)}})
    await audit(user, "cambio_password", "usuario", user["id"])
    return {"ok": True}


@router.get("/usuarios")
async def list_users(user: dict = Depends(is_admin)):
    return await db.usuarios.find({}, {"_id": 0, "password": 0}).sort("username", 1).to_list(500)


@router.post("/usuarios")
async def create_user(data: UserIn, user: dict = Depends(is_admin)):
    if data.rol not in ROLES:
        raise HTTPException(400, "Perfil no válido")
    if not data.password or len(data.password) < 8:
        raise HTTPException(400, "La contraseña debe tener al menos 8 caracteres")
    uname = data.username.strip().lower()
    if await db.usuarios.find_one({"username": uname}):
        raise HTTPException(400, "Ese nombre de usuario ya existe")
    doc = {**data.model_dump(), "id": new_id(), "username": uname, "password": hash_password(data.password), "creado": now_iso()}
    await db.usuarios.insert_one(doc)
    await audit(user, "alta", "usuario", doc["id"], f"{uname} ({data.rol})")
    return {k: v for k, v in doc.items() if k not in ("password", "_id")}


@router.put("/usuarios/{uid}")
async def update_user(uid: str, data: UserIn, user: dict = Depends(is_admin)):
    if data.rol not in ROLES:
        raise HTTPException(400, "Perfil no válido")
    upd = {"nombre": data.nombre, "rol": data.rol, "activo": data.activo, "ver_datos_sensibles": data.ver_datos_sensibles}
    if uid == user["id"] and (data.rol != "admin" or not data.activo):
        raise HTTPException(400, "No puede quitarse a sí mismo el perfil de administrador")
    if data.password:
        if len(data.password) < 8:
            raise HTTPException(400, "La contraseña debe tener al menos 8 caracteres")
        upd["password"] = hash_password(data.password)
    await db.usuarios.update_one({"id": uid}, {"$set": upd})
    await audit(user, "modificacion", "usuario", uid, f"perfil {data.rol}, activo {data.activo}")
    return await db.usuarios.find_one({"id": uid}, {"_id": 0, "password": 0})
