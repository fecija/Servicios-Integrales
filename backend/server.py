import asyncio
import logging
from contextlib import suppress
from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from pymongo import ASCENDING, DESCENDING, IndexModel
import os
from core import db, client
import routes_auth
import routes_master
import routes_docs
import routes_facturas
import routes_gastos
import routes_backup
import routes_personal
import routes_informes
import lectura_facturas

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def ix(*fields, unique=False, sparse=False):
    return IndexModel([(f, ASCENDING) for f in fields], name="_".join(fields), unique=unique, sparse=sparse)


INDEXES = {
    "usuarios": [ix("id", unique=True), ix("username", unique=True)],
    "clientes": [ix("id", unique=True), ix("nombre")],
    "lugares": [ix("id", unique=True), ix("cliente_id")],
    "catalogo": [ix("id", unique=True), ix("codigo")],
    "proveedores": [ix("id", unique=True)],
    "series": [ix("id", unique=True), ix("codigo", unique=True)],
    "presupuestos": [ix("id", unique=True), ix("cliente_id"), ix("estado"), ix("numero")],
    "trabajos": [ix("id", unique=True), ix("cliente_id"), ix("presupuesto_id"), ix("referencia")],
    "contratos": [ix("id", unique=True), ix("cliente_id")],
    "facturas": [ix("id", unique=True), ix("cliente_id"), ix("trabajo_id"), ix("contrato_id", "periodo"), ix("estado", "fecha"),
                 IndexModel([("numero", ASCENDING)], name="numero_unique", unique=True, partialFilterExpression={"numero": {"$type": "string"}})],
    "cobros": [ix("id", unique=True), ix("factura_id"), ix("fecha")],
    "gastos": [ix("id", unique=True), ix("trabajo_id"), ix("presupuesto_id"), ix("ambito", "fecha")],
    "registros_facturacion": [ix("id", unique=True), ix("secuencia", unique=True), ix("factura_id")],
    "eventos_sif": [ix("secuencia", unique=True)],
    "auditoria": [IndexModel([("fecha", DESCENDING)], name="fecha_desc")],
    "archivos": [ix("id", unique=True)],
    "copias": [ix("id", unique=True)],
    "trabajadores": [ix("id", unique=True)],
    "costes_mensuales": [ix("id", unique=True), ix("trabajador_id", "periodo", unique=True), ix("periodo"), ix("imputaciones.destino_id")],
    "cierres_personal": [ix("periodo", unique=True)],
}


async def ensure_indexes():
    for coll, models in INDEXES.items():
        for m in models:
            try:
                await db[coll].create_indexes([m])
            except Exception as exc:
                logger.error("ensure_indexes(%s.%s): %s", coll, m.document["name"], exc)


app = FastAPI(title="Gestión Integral")
for r in (routes_auth, routes_master, routes_docs, routes_facturas, routes_gastos, routes_backup, routes_personal, routes_informes, lectura_facturas):
    app.include_router(r.router)


@app.get("/api/")
async def root():
    return {"app": "Gestión Integral", "ok": True}


app.add_middleware(CORSMiddleware, allow_credentials=True, allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
async def startup():
    app.state.tasks = [asyncio.create_task(ensure_indexes()), asyncio.create_task(routes_backup.auto_backup_loop()),
                       asyncio.create_task(routes_docs.sync_trabajos_activos())]


@app.on_event("shutdown")
async def shutdown():
    for t in app.state.tasks:
        t.cancel()
        with suppress(asyncio.CancelledError):
            await t
    client.close()


FRONTEND_BUILD = os.environ.get("FRONTEND_BUILD")
if FRONTEND_BUILD and os.path.isdir(FRONTEND_BUILD):
    from pathlib import Path
    from fastapi import HTTPException
    from fastapi.responses import FileResponse
    _root = Path(FRONTEND_BUILD).resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(404, "No encontrado")
        f = (_root / full_path).resolve()
        if full_path and f.is_file() and _root in f.parents:
            return FileResponse(f)
        return FileResponse(_root / "index.html", headers={"Cache-Control": "no-cache"})
