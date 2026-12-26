# In-process regression tests: trabajo estado 'facturado' sync on invoice emit/annul (TEMP DB only, never preview DB)
# Run: cd /app/backend && python -m pytest tests/test_trabajos_facturado.py -v -p no:xdist
import os
import sys
import asyncio

os.environ["DB_NAME"] = "gi_tmp_trabajos_test"
os.environ["DATA_DIR"] = "/tmp/gi_tmp_trab"
sys.path.insert(0, "/app/backend")

import httpx  # noqa: E402
import pytest  # noqa: E402
import server  # noqa: E402
import routes_docs  # noqa: E402
from core import client, db, new_id, now_iso  # noqa: E402

assert db.name == "gi_tmp_trabajos_test"


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


@pytest.fixture(scope="module")
def ctx():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    async def setup():
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app), base_url="http://t/api")
        r = await c.post("/auth/setup", json={"username": "admin", "nombre": "A", "password": "Admin1234!",
                                              "empresa_nombre": "TEST SL", "empresa_nif": "B12345678"})
        assert r.status_code == 200, r.text
        c.headers["Authorization"] = f"Bearer {r.json()['token']}"
        cli = (await c.post("/m/clientes", json={"nombre": "TEST_Cli", "nif": "B11111111", "direccion": "C/ Test 1"})).json()
        return c, cli["id"]

    c, cid = loop.run_until_complete(setup())
    yield {"c": c, "cid": cid}

    async def teardown():
        await c.aclose()
        await client.drop_database("gi_tmp_trabajos_test")
    loop.run_until_complete(teardown())


async def _ok(r, code=200):
    assert r.status_code == code, f"{r.request.url} -> {r.status_code} {r.text}"
    return r.json()


async def presupuesto_aprobado(c, cid, precio=1000):
    p = await _ok(await c.post("/presupuestos", json={"cliente_id": cid, "titulo": "TEST_Obra",
                                                      "lineas": [{"descripcion": "Obra", "cantidad": 1, "precio": precio, "tipo_iva": 21}]}))
    await _ok(await c.post(f"/presupuestos/{p['id']}/estado", json={"estado": "presentado"}))
    await _ok(await c.post(f"/presupuestos/{p['id']}/estado", json={"estado": "aprobado"}))
    return p


async def factura(c, cid, tid, precio, clase="trabajo", pres=None, emitir=True):
    f = await _ok(await c.post("/facturas", json={"clase": clase, "cliente_id": cid, "trabajo_id": tid, "presupuesto_id": pres,
                                                  "lineas": [{"descripcion": "X", "cantidad": 1, "precio": precio, "tipo_iva": 21}]}))
    if emitir:
        await _ok(await c.post(f"/facturas/{f['id']}/emitir", json={}))
    return f


async def estado(c, tid):
    return (await _ok(await c.get(f"/trabajos/{tid}")))["estado"]


async def ids(c, est):
    return [t["id"] for t in await _ok(await c.get(f"/trabajos?estado={est}"))]


# Flow 1: presupuesto aprobado -> trabajo -> full factura from trabajo -> emitir -> facturado; anular -> finalizado
def test_full_flow_and_anular(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        p = await presupuesto_aprobado(c, cid, 1000)
        t = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-trabajo"))
        assert t["estado"] == "en_curso" and t["importe_presupuestado"] == 1000
        assert t["id"] in await ids(c, "activos")
        f = await factura(c, cid, t["id"], 1000, pres=p["id"])
        assert await estado(c, t["id"]) == "facturado"
        assert t["id"] not in await ids(c, "activos")
        assert t["id"] in await ids(c, "facturado")
        assert t["id"] in await ids(c, "todos")
        assert t["id"] in await ids(c, "")
        await _ok(await c.post(f"/facturas/{f['id']}/anular", json={"motivo": "TEST"}))
        assert await estado(c, t["id"]) == "finalizado"
        assert t["id"] in await ids(c, "activos")
    run(go())


# Flow 2: convertir-trabajo then presupuesto convertir-factura -> emitir -> facturado
def test_pres_convertir_factura(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        p = await presupuesto_aprobado(c, cid, 500)
        t = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-trabajo"))
        f = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-factura"))
        assert f["trabajo_id"] == t["id"]
        await _ok(await c.post(f"/facturas/{f['id']}/emitir", json={}))
        assert await estado(c, t["id"]) == "facturado"
    run(go())


# Flow 2b (edge): factura from presupuesto emitted BEFORE convertir-trabajo -> new trabajo already fully invoiced
def test_factura_before_trabajo(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        p = await presupuesto_aprobado(c, cid, 300)
        f = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-factura"))
        await _ok(await c.post(f"/facturas/{f['id']}/emitir", json={}))
        t = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-trabajo"))
        ctx["edge_tid"] = t["id"]
        e = await estado(c, t["id"])
        assert e == "facturado", f"trabajo created from fully invoiced presupuesto stays '{e}' (no sync in convertir-trabajo)"
    run(go())


# Flow 3: partial invoices 50% + 50%
def test_parciales(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        p = await presupuesto_aprobado(c, cid, 1000)
        t = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-trabajo"))
        await factura(c, cid, t["id"], 500, clase="parcial")
        assert await estado(c, t["id"]) == "en_curso"
        assert t["id"] in await ids(c, "activos")
        await factura(c, cid, t["id"], 500, clase="parcial")
        assert await estado(c, t["id"]) == "facturado"
    run(go())


# Rectificativa total (modo I) of a facturado trabajo -> back to finalizado
def test_rectificativa_reverts(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        p = await presupuesto_aprobado(c, cid, 200)
        t = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-trabajo"))
        f = await factura(c, cid, t["id"], 200)
        assert await estado(c, t["id"]) == "facturado"
        r = await _ok(await c.post(f"/facturas/{f['id']}/rectificar", json={"tipo_rectificativa": "R1", "modo": "I", "motivo": "TEST"}))
        assert r["trabajo_id"] == t["id"]
        await _ok(await c.post(f"/facturas/{r['id']}/emitir", json={}))
        assert await estado(c, t["id"]) == "finalizado"
    run(go())


# importe_presupuestado 0: ordinary invoice -> facturado; parcial alone -> stays active
def test_presupuesto_cero(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        t = await _ok(await c.post("/trabajos", json={"cliente_id": cid, "titulo": "TEST_Cero", "importe_presupuestado": 0}))
        await factura(c, cid, t["id"], 100, clase="parcial")
        assert await estado(c, t["id"]) == "en_curso"
        t2 = await _ok(await c.post("/trabajos", json={"cliente_id": cid, "titulo": "TEST_Cero2", "importe_presupuestado": 0}))
        await factura(c, cid, t2["id"], 100, clase="ordinaria")
        assert await estado(c, t2["id"]) == "facturado"
    run(go())


# Manual 'cerrado' / 'anulado' never changed
def test_cerrado_no_cambia(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        for est in ("cerrado", "anulado"):
            t = await _ok(await c.post("/trabajos", json={"cliente_id": cid, "titulo": f"TEST_{est}", "importe_presupuestado": 100}))
            await _ok(await c.put(f"/trabajos/{t['id']}", json={"estado": est}))
            f = await factura(c, cid, t["id"], 100)
            assert await estado(c, t["id"]) == est
            await _ok(await c.post(f"/facturas/{f['id']}/anular", json={"motivo": "TEST"}))
            assert await estado(c, t["id"]) == est
        assert (await c.put(f"/trabajos/{t['id']}", json={"estado": "xx"})).status_code == 400
    run(go())


# Startup sync: active trabajo with emitted invoice inserted directly -> facturado; under-invoiced stays
def test_startup_sync(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        tid, tid2 = new_id(), new_id()
        for i, imp in ((tid, 400), (tid2, 1000)):
            await db.trabajos.insert_one({"id": i, "referencia": f"TEST-{i[:4]}", "cliente_id": cid, "cliente_nombre": "TEST_Cli",
                                          "titulo": "TEST_sync", "importe_presupuestado": imp, "estado": "finalizado", "creado": now_iso()})
            await db.facturas.insert_one({"id": new_id(), "trabajo_id": i, "estado": "emitida", "clase": "trabajo",
                                          "base_imponible": 400, "total": 484, "creado": now_iso()})
        await routes_docs.sync_trabajos_activos()
        assert (await db.trabajos.find_one({"id": tid}))["estado"] == "facturado"
        assert (await db.trabajos.find_one({"id": tid2}))["estado"] == "finalizado"
    run(go())
