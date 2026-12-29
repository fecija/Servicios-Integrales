# In-process regression tests: supplier invoice reading (lectura de facturas: QR / PDF text / IA) - TEMP DB only, never preview DB
# Run: cd /app/backend && python -m pytest tests/test_lectura_facturas.py -v -n 0
# Set LECTURA_IA=0 to skip the (paid) AI calls.
import os
import sys
import io
import asyncio

os.environ["DB_NAME"] = "gi_tmp_lectura_t1"
os.environ["DATA_DIR"] = "/tmp/gi_tmp_lectura_t1"
sys.path.insert(0, "/app/backend")

import httpx  # noqa: E402
import pytest  # noqa: E402
import qrcode  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402
from reportlab.lib.utils import ImageReader  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
import server  # noqa: E402
from core import client, db  # noqa: E402

assert db.name == "gi_tmp_lectura_t1"
IA = os.environ.get("LECTURA_IA", "1") == "1"
QR_URL = "https://www2.agenciatributaria.gob.es/wlpl/TIKE-CONT/ValidarQR?nif=B87654321&numserie=FV-2026/0457&fecha=15-12-2026&importe=1452.00"


def pdf_lines(lines):
    b = io.BytesIO(); c = canvas.Canvas(b); y = 800
    for l in lines:
        c.drawString(60, y, l); y -= 22
    c.save(); return b.getvalue()


PDF_TXT = ["Ferreteria Martinez S.L.", "C/ Mayor 12, Madrid", "CIF: B-87654321", "FACTURA", "Factura nº: FM-2026-118", "Fecha: 12/12/2026",
           "Cliente: TEST Servicios SL  NIF B12345678", "Tornillería y material   1.000,00", "Base imponible 1.000,00", "IVA 21% 210,00", "TOTAL FACTURA 1.210,00 €"]
PDF_MULTI = ["Suministros Lopez SL", "NIF: B99887766", "Factura nº: SL-77", "Fecha: 01/12/2026", "Cliente: TEST Servicios SL B12345678",
             "Base 21% 100,00  IVA 21% 21,00", "Base 10% 200,00  IVA 10% 20,00", "TOTAL A PAGAR 341,00 €"]


def pdf_qr():
    b = io.BytesIO(); c = canvas.Canvas(b)
    buf = io.BytesIO(); qrcode.make(QR_URL).save(buf, "PNG"); buf.seek(0)
    c.drawImage(ImageReader(buf), 60, 500, 200, 200); c.save(); return b.getvalue()


def png_qr():
    buf = io.BytesIO(); qrcode.make(QR_URL).save(buf, "PNG"); return buf.getvalue()


def jpg_foto(lines):
    im = Image.new("RGB", (1100, 60 * len(lines) + 100), "white"); d = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 30)
    except OSError:
        f = ImageFont.load_default()
    y = 40
    for l in lines:
        d.text((50, y), l, fill="black", font=f); y += 60
    buf = io.BytesIO(); im.save(buf, "JPEG"); return buf.getvalue()


FOTO = ["JARDINES DEL SUR SL", "NIF B11223344", "Avda. Andalucía 5, Sevilla", "", "FACTURA N.º JS-0099", "Fecha 03/11/2026", "",
        "Poda de arbolado 500,00", "Abono orgánico 100,00", "Base 600,00   IVA 10% 60,00", "TOTAL 660,00 EUR"]
FOTO_MULTI = ["COMERCIAL NORTE SA", "CIF A28000001", "Factura num. CN-5512", "Fecha 20/11/2026", "Cliente TEST Servicios SL",
              "Base 21%: 100,00  Cuota: 21,00", "Base 10%: 50,00  Cuota: 5,00", "TOTAL FACTURA 176,00 EUR"]


@pytest.fixture(scope="module")
def ctx():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    async def setup():
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app), base_url="http://t/api", timeout=180)
        r = await c.post("/auth/setup", json={"username": "admin", "nombre": "A", "password": "Admin1234!",
                                              "empresa_nombre": "TEST Servicios SL", "empresa_nif": "B12345678"})
        assert r.status_code == 200, r.text
        c.headers["Authorization"] = f"Bearer {r.json()['token']}"
        for u, rol in (("t_editor", "editor"), ("t_consulta", "consulta")):
            r = await c.post("/auth/usuarios", json={"username": u, "nombre": u, "rol": rol, "password": "Test1234!"})
            assert r.status_code == 200, r.text
        tok = {}
        for u in ("t_editor", "t_consulta"):
            r = await c.post("/auth/login", json={"username": u, "password": "Test1234!"})
            assert r.status_code == 200, r.text
            tok[u] = {"Authorization": f"Bearer {r.json()['token']}"}
        return c, tok

    c, tok = loop.run_until_complete(setup())
    yield {"c": c, "tok": tok, "loop": loop}

    async def teardown():
        await c.aclose()
        await client.drop_database("gi_tmp_lectura_t1")
    loop.run_until_complete(teardown())


def run(ctx, coro):
    return ctx["loop"].run_until_complete(coro)


def leer(ctx, name, data, ct, headers=None):
    return run(ctx, ctx["c"].post("/gastos/leer-factura", files={"file": (name, data, ct)}, headers=headers))


def gasto_body(**kw):
    b = {"fecha": "2026-12-12", "concepto": "TEST_Material", "total": 1210, "tratamiento_iva": "sujeto", "tipo_iva": 21, "deducible": True,
         "ambito": "explotacion", "categoria": "materiales"}
    b.update(kw); return b


# --- Local text PDF reading
def test_pdf_texto(ctx):
    r = leer(ctx, "texto.pdf", pdf_lines(PDF_TXT), "application/pdf")
    assert r.status_code == 200, r.text
    j = r.json(); d = j["datos"]
    assert j["origen"] == "texto"
    assert d["proveedor_nif"] == "B87654321"
    assert d["proveedor_nombre"].startswith("Ferreteria Martinez")
    assert d["numero_factura"] == "FM-2026-118"
    assert d["fecha"] == "2026-12-12"
    assert d["total"] == 1210.0
    assert [x["tipo_iva"] for x in d["desglose"]] == [21.0]
    assert j["archivo_id"]
    a = run(ctx, db.archivos.find_one({"id": j["archivo_id"]}))
    assert a["pendiente"] is True and a["gasto_id"] is None


def test_pdf_multi_tipos(ctx):
    j = leer(ctx, "multi.pdf", pdf_lines(PDF_MULTI), "application/pdf").json()
    assert j["origen"] == "texto", j
    assert j["datos"]["total"] == 341.0
    assert sorted(x["tipo_iva"] for x in j["datos"]["desglose"]) == [10.0, 21.0]
    assert any("varios tipos de IVA" in a for a in j["avisos"])


# --- VERI*FACTU QR (image and PDF) - no IA call
def test_qr_png_y_pdf(ctx, monkeypatch):
    import lectura_facturas

    async def boom(*a, **k):
        raise AssertionError("IA should not be called")
    monkeypatch.setattr(lectura_facturas, "leer_ia", boom)
    for name, data, ct in (("qr.png", png_qr(), "image/png"), ("qr.pdf", pdf_qr(), "application/pdf")):
        j = leer(ctx, name, data, ct).json()
        assert j["origen"] == "qr", (name, j)
        d = j["datos"]
        assert d["proveedor_nif"] == "B87654321" and d["numero_factura"] == "FV-2026/0457" and d["fecha"] == "2026-12-15" and d["total"] == 1452.0
        assert not any("IA" in a for a in j["avisos"])


def test_tipo_no_admitido_y_permisos(ctx):
    r = leer(ctx, "x.heic", b"xx", "image/heic")
    assert r.status_code == 400 and "HEIC" in r.json()["detail"]
    r = leer(ctx, "t.pdf", pdf_lines(PDF_TXT), "application/pdf", headers=ctx["tok"]["t_consulta"])
    assert r.status_code == 403
    r = leer(ctx, "t.pdf", pdf_lines(PDF_TXT), "application/pdf", headers=ctx["tok"]["t_editor"])
    assert r.status_code == 200 and r.json()["origen"] == "texto"


# --- Known supplier, gasto with archivo_id, duplicate warning, discard
def test_proveedor_conocido_vinculo_duplicado_descartar(ctx):
    c = ctx["c"]
    j = leer(ctx, "texto.pdf", pdf_lines(PDF_TXT), "application/pdf").json()
    aid = j["archivo_id"]
    p = run(ctx, c.post("/m/proveedores", json={"nombre": "TEST_Ferreteria Martinez", "nif": "B87654321"})).json()
    g = run(ctx, c.post("/gastos", json=gasto_body(proveedor_id=p["id"], numero_justificante="FM-2026-118", archivo_id=aid,
                                                   lectura={"origen": "texto", "archivo": "texto.pdf", "x": 1})))
    assert g.status_code == 200, g.text
    g = g.json()
    assert [a["id"] for a in g["adjuntos"]] == [aid]
    assert g["lectura"] == {"origen": "texto", "archivo": "texto.pdf"}
    a = run(ctx, db.archivos.find_one({"id": aid}))
    assert a["pendiente"] is False and a["gasto_id"] == g["id"]
    lst = run(ctx, c.get("/gastos?ambito=explotacion")).json()
    assert any(x["id"] == g["id"] and x["adjuntos"] for x in lst)
    # DELETE on linked file does nothing
    run(ctx, c.delete(f"/gastos/leer-factura/{aid}"))
    assert run(ctx, db.archivos.find_one({"id": aid})) is not None
    assert run(ctx, c.get(f"/archivos/{aid}")).status_code == 200
    # second reading: known supplier + duplicate
    j2 = leer(ctx, "texto.pdf", pdf_lines(PDF_TXT), "application/pdf").json()
    assert j2["datos"]["proveedor_id"] == p["id"]
    assert j2["datos"]["proveedor_nombre_registrado"] == "TEST_Ferreteria Martinez"
    assert any(a.startswith("Ya existe un gasto") for a in j2["avisos"]), j2["avisos"]
    # discard pending
    r = run(ctx, c.delete(f"/gastos/leer-factura/{j2['archivo_id']}"))
    assert r.status_code == 200
    assert run(ctx, db.archivos.find_one({"id": j2["archivo_id"]})) is None


# --- Existing gasto create/edit without lectura
def test_gasto_sin_lectura(ctx):
    c = ctx["c"]
    g = run(ctx, c.post("/gastos", json=gasto_body(ambito="central", categoria="alquileres", total=121))).json()
    assert g["adjuntos"] == [] and "lectura" not in g and g["base"] == 100.0
    u = run(ctx, c.put(f"/gastos/{g['id']}", json=gasto_body(ambito="central", categoria="alquileres", total=242)))
    assert u.status_code == 200 and u.json()["base"] == 200.0


# --- Config (admin only) and IA disabled
def test_config_y_ia_desactivada(ctx):
    c = ctx["c"]
    cfg = run(ctx, c.get("/lectura/config")).json()
    assert cfg["activa"] is True and cfg["clave_configurada"] is True and cfg["origen_clave"] == "entorno"
    assert run(ctx, c.get("/lectura/config", headers=ctx["tok"]["t_editor"])).status_code == 403
    assert run(ctx, c.put("/lectura/config", json={"activa": False}, headers=ctx["tok"]["t_editor"])).status_code == 403
    r = run(ctx, c.put("/lectura/config", json={"activa": False}))
    assert r.status_code == 200 and r.json()["activa"] is False
    j = leer(ctx, "foto.jpg", jpg_foto(FOTO), "image/jpeg").json()
    assert j["origen"] == "ninguno"
    assert any("desactivada" in a for a in j["avisos"]), j["avisos"]
    assert run(ctx, c.put("/lectura/config", json={"activa": True})).json()["activa"] is True


# --- AI path (paid, ~30 s each)
@pytest.mark.skipif(not IA, reason="IA disabled")
def test_ia_foto(ctx):
    j = leer(ctx, "foto.jpg", jpg_foto(FOTO), "image/jpeg").json()
    print("IA foto", j)
    assert j["origen"] == "ia", j
    d = j["datos"]
    assert d["proveedor_nif"] == "B11223344"
    assert d["total"] == 660.0
    assert d["fecha"] == "2026-11-03"
    assert "JS-0099" in (d["numero_factura"] or "")


@pytest.mark.skipif(not IA, reason="IA disabled")
def test_ia_foto_multi_iva(ctx):
    j = leer(ctx, "multi.jpg", jpg_foto(FOTO_MULTI), "image/jpeg").json()
    print("IA multi", j)
    assert j["origen"] == "ia", j
    des = j["datos"]["desglose"]
    assert sorted(x["tipo_iva"] for x in des) == [10.0, 21.0]
    assert all(x["base"] is not None for x in des)
    assert j["datos"]["total"] == 176.0
