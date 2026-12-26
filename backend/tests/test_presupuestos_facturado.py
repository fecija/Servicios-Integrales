# In-process regression tests: presupuesto estado 'facturado' + duplicate-invoice protection (TEMP DB only, never preview DB)
# Run: cd /app/backend && python -m pytest tests/test_presupuestos_facturado.py -v -p no:xdist
import os
import sys
import asyncio

os.environ["DB_NAME"] = "gi_tmp_pres_fact_test"
os.environ["DATA_DIR"] = "/tmp/gi_tmp_pres_fact"
sys.path.insert(0, "/app/backend")

import httpx  # noqa: E402
import pytest  # noqa: E402
import server  # noqa: E402
import routes_docs  # noqa: E402
from core import client, db, new_id, now_iso  # noqa: E402

assert db.name == "gi_tmp_pres_fact_test"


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
        await client.drop_database("gi_tmp_pres_fact_test")
    loop.run_until_complete(teardown())


async def _ok(r, code=200):
    assert r.status_code == code, f"{r.request.url} -> {r.status_code} {r.text}"
    return r.json()


async def pres_aprobado(c, cid, precio=1000):
    p = await _ok(await c.post("/presupuestos", json={"cliente_id": cid, "titulo": "TEST_Obra",
                                                      "lineas": [{"descripcion": "Obra", "cantidad": 1, "precio": precio, "tipo_iva": 21}]}))
    await _ok(await c.post(f"/presupuestos/{p['id']}/estado", json={"estado": "presentado"}))
    await _ok(await c.post(f"/presupuestos/{p['id']}/estado", json={"estado": "aprobado"}))
    return p


async def pest(c, pid):
    return (await _ok(await c.get(f"/presupuestos/{pid}")))["estado"]


async def pids(c, est):
    return [p["id"] for p in await _ok(await c.get(f"/presupuestos?estado={est}"))]


# Flow 1: approve -> convertir-factura -> emitir -> facturado, list filters, 400 on re-invoice, anular -> aprobado
def test_full_flow(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        p = await pres_aprobado(c, cid, 1000)
        assert p["id"] in await pids(c, "aprobado")
        f = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-factura"))
        assert f["presupuesto_id"] == p["id"] and f["estado"] == "borrador"
        # second convertir without emitting -> 400 borrador exists
        r = await c.post(f"/presupuestos/{p['id']}/convertir-factura")
        assert r.status_code == 400 and "borrador" in r.json()["detail"].lower()
        r = await c.post(f"/presupuestos/{p['id']}/convertir-factura", json={"confirmar": True})
        assert r.status_code == 400
        await _ok(await c.post(f"/facturas/{f['id']}/emitir", json={}))
        assert await pest(c, p["id"]) == "facturado"
        assert p["id"] not in await pids(c, "aprobado")
        assert p["id"] in await pids(c, "facturado")
        assert p["id"] in await pids(c, "")
        d = await _ok(await c.get(f"/presupuestos/{p['id']}"))
        assert d["importe_facturado"] == 1000 and len(d["facturas"]) == 1 and d["facturas"][0]["estado"] == "emitida"
        assert d["historial"][-1]["estado"] == "facturado" and d["historial"][-1]["usuario"] == "sistema"
        r = await c.post(f"/presupuestos/{p['id']}/convertir-factura", json={"confirmar": True})
        assert r.status_code == 400 and "facturado" in r.json()["detail"].lower()
        # manual estado change blocked
        assert (await c.post(f"/presupuestos/{p['id']}/estado", json={"estado": "facturado"})).status_code == 400
        assert (await c.post(f"/presupuestos/{p['id']}/estado", json={"estado": "aprobado"})).status_code == 400
        # convertir-trabajo allowed on facturado
        t = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-trabajo"))
        assert (await _ok(await c.get(f"/trabajos/{t['id']}")))["estado"] == "facturado"
        assert await pest(c, p["id"]) == "facturado"
        # anular -> back to aprobado, trabajo back to finalizado
        await _ok(await c.post(f"/facturas/{f['id']}/anular", json={"motivo": "TEST"}))
        assert await pest(c, p["id"]) == "aprobado"
        assert p["id"] in await pids(c, "aprobado")
        assert (await _ok(await c.get(f"/trabajos/{t['id']}")))["estado"] == "finalizado"
        d = await _ok(await c.get(f"/presupuestos/{p['id']}"))
        assert d["importe_facturado"] == 0
        # after annulment a new invoice can be created again (no emitted -> no 409)
        f2 = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-factura"))
        assert f2["trabajo_id"] == t["id"]
    run(go())


# manual estado 'facturado' on fresh presupuesto -> 400
def test_manual_facturado_rejected(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        p = await _ok(await c.post("/presupuestos", json={"cliente_id": cid, "titulo": "TEST_M",
                                                          "lineas": [{"descripcion": "X", "cantidad": 1, "precio": 10, "tipo_iva": 21}]}))
        r = await c.post(f"/presupuestos/{p['id']}/estado", json={"estado": "facturado"})
        assert r.status_code == 400
        assert await pest(c, p["id"]) == "en_preparacion"
        # convertir-factura on not-approved -> 400
        assert (await c.post(f"/presupuestos/{p['id']}/convertir-factura")).status_code == 400
    run(go())


# Flow 2: trabajo partial invoices 50% -> stays aprobado; 409 / confirmar; second partial -> facturado
def test_parciales_via_trabajo(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        p = await pres_aprobado(c, cid, 1000)
        t = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-trabajo"))
        f1 = await _ok(await c.post("/facturas", json={"clase": "parcial", "cliente_id": cid, "trabajo_id": t["id"],
                                                       "lineas": [{"descripcion": "50%", "cantidad": 1, "precio": 500, "tipo_iva": 21}]}))
        # borrador on trabajo blocks convertir-factura too
        r = await c.post(f"/presupuestos/{p['id']}/convertir-factura")
        assert r.status_code == 400, r.text
        await _ok(await c.post(f"/facturas/{f1['id']}/emitir", json={}))
        assert await pest(c, p["id"]) == "aprobado"
        assert (await _ok(await c.get(f"/presupuestos/{p['id']}")))["importe_facturado"] == 500
        r = await c.post(f"/presupuestos/{p['id']}/convertir-factura")
        assert r.status_code == 409, r.text
        assert "500.00" in r.json()["detail"]
        b = await _ok(await c.post(f"/presupuestos/{p['id']}/convertir-factura", json={"confirmar": True}))
        assert b["estado"] == "borrador" and b["trabajo_id"] == t["id"] and b["presupuesto_id"] == p["id"]
        await _ok(await c.delete(f"/facturas/{b['id']}"))
        f2 = await _ok(await c.post("/facturas", json={"clase": "parcial", "cliente_id": cid, "trabajo_id": t["id"],
                                                       "lineas": [{"descripcion": "50%", "cantidad": 1, "precio": 500, "tipo_iva": 21}]}))
        await _ok(await c.post(f"/facturas/{f2['id']}/emitir", json={}))
        assert await pest(c, p["id"]) == "facturado"
        assert (await _ok(await c.get(f"/trabajos/{t['id']}")))["estado"] == "facturado"
        # rectificativa total of one partial -> back to aprobado
        rf = await _ok(await c.post(f"/facturas/{f2['id']}/rectificar", json={"tipo_rectificativa": "R1", "modo": "I", "motivo": "TEST"}))
        await _ok(await c.post(f"/facturas/{rf['id']}/emitir", json={}))
        assert await pest(c, p["id"]) == "aprobado"
        assert (await _ok(await c.get(f"/presupuestos/{p['id']}")))["importe_facturado"] == 500
    run(go())


# Startup sync: approved presupuesto with emitted invoice inserted directly -> facturado; under-invoiced stays
def test_startup_sync(ctx):
    async def go():
        c, cid = ctx["c"], ctx["cid"]
        p1 = await pres_aprobado(c, cid, 400)
        p2 = await pres_aprobado(c, cid, 1000)
        for pid in (p1["id"], p2["id"]):
            await db.facturas.insert_one({"id": new_id(), "presupuesto_id": pid, "trabajo_id": None, "estado": "emitida",
                                          "clase": "trabajo", "base_imponible": 400, "total": 484, "creado": now_iso()})
        await routes_docs.sync_trabajos_activos()
        assert (await db.presupuestos.find_one({"id": p1["id"]}))["estado"] == "facturado"
        assert (await db.presupuestos.find_one({"id": p2["id"]}))["estado"] == "aprobado"
        # rechazado presupuesto never touched
        p3 = await _ok(await c.post("/presupuestos", json={"cliente_id": cid, "titulo": "TEST_R",
                                                           "lineas": [{"descripcion": "X", "cantidad": 1, "precio": 10, "tipo_iva": 21}]}))
        await _ok(await c.post(f"/presupuestos/{p3['id']}/estado", json={"estado": "rechazado"}))
        await db.facturas.insert_one({"id": new_id(), "presupuesto_id": p3["id"], "estado": "emitida", "clase": "trabajo",
                                      "base_imponible": 10, "total": 12.1, "creado": now_iso()})
        await routes_docs.sync_trabajos_activos()
        assert (await db.presupuestos.find_one({"id": p3["id"]}))["estado"] == "rechazado"
    run(go())
