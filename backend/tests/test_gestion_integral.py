# Regression suite: Gestión Integral (Fase 1+2) - auth, maestros, presupuestos, trabajos, facturas VERI*FACTU, cobros, contratos, gastos, roles, backups
import os
import io
from datetime import date
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"username": "admin", "password": "Admin1234!"}


def login(username, password):
    r = requests.post(f"{API}/auth/login", json={"username": username, "password": password})
    return r


@pytest.fixture(scope="module")
def s():
    r = login(**ADMIN)
    if r.status_code != 200:
        pytest.skip("admin login failed")
    ses = requests.Session()
    ses.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return ses


# ---- Auth ----
class TestAuth:
    def test_login_ok(self):
        r = login(**ADMIN)
        assert r.status_code == 200
        assert r.json()["user"]["rol"] == "admin" and "password" not in r.json()["user"]

    def test_login_bad(self):
        r = login("admin", "wrong")
        assert r.status_code == 401
        assert "incorrectos" in r.json()["detail"]

    def test_no_token(self):
        assert requests.get(f"{API}/m/clientes").status_code == 401


# ---- Robustness: regex special chars in search ----
class TestSearchRobust:
    def test_clientes_regex_chars(self, s):
        r = s.get(f"{API}/m/clientes", params={"q": "("})
        assert r.status_code == 200, f"regex injection -> {r.status_code}"

    def test_buscar_regex_chars(self, s):
        r = s.get(f"{API}/buscar", params={"q": "["})
        assert r.status_code == 200, f"regex injection -> {r.status_code}"


# ---- End-to-end business flow (ordered) ----
class TestFlow:
    st = {}

    def test_01_maestros(self, s):
        c = s.post(f"{API}/m/clientes", json={"nombre": "TEST_Cliente QA", "nif": "b99999999", "direccion": "C/ QA 1", "tipo": "empresa",
                                               "contactos": [{"nombre": "TEST_Ana", "telefono": "600000000"}]})
        assert c.status_code == 200
        cli = c.json()
        assert cli["nif"] == "B99999999" and cli["contactos"][0]["nombre"] == "TEST_Ana"
        self.st["cli"] = cli["id"]
        g = s.get(f"{API}/m/clientes/{cli['id']}").json()
        assert g["nombre"] == "TEST_Cliente QA"
        u = s.put(f"{API}/m/clientes/{cli['id']}", json={"telefono": "911111111"})
        assert u.json()["telefono"] == "911111111"
        l = s.post(f"{API}/m/lugares", json={"cliente_id": cli["id"], "nombre": "TEST_Lugar QA", "direccion": "C/ QA 2"})
        assert l.status_code == 200
        self.st["lug"] = l.json()["id"]
        k = s.post(f"{API}/m/catalogo", json={"codigo": "TEST_JAR", "descripcion": "TEST_Jardinería hora", "precio": 25, "tipo_iva": 21, "unidad": "h"})
        assert k.status_code == 200
        self.st["cat"] = k.json()
        p = s.post(f"{API}/m/proveedores", json={"nombre": "TEST_Proveedor QA", "nif": "A11111111"})
        assert p.status_code == 200
        self.st["prov"] = p.json()["id"]
        # client without NIF
        n = s.post(f"{API}/m/clientes", json={"nombre": "TEST_SinNIF", "direccion": "C/ X"})
        self.st["cli_nonif"] = n.json()["id"]
        # delete client with lugares blocked
        d = s.delete(f"{API}/m/clientes/{cli['id']}")
        assert d.status_code == 400

    def test_02_presupuesto(self, s):
        cat = self.st["cat"]
        lineas = [
            {"servicio_id": cat["id"], "descripcion": cat["descripcion"], "cantidad": 4, "precio": 25, "descuento": 10, "tipo_iva": 21, "tratamiento_iva": "sujeto"},
            {"descripcion": "TEST_Libre 10%", "cantidad": 1, "precio": 200, "tipo_iva": 10, "tratamiento_iva": "sujeto"},
            {"descripcion": "TEST_Exenta", "cantidad": 1, "precio": 50, "tratamiento_iva": "exento", "causa_exencion": "E1"},
        ]
        r = s.post(f"{API}/presupuestos", json={"cliente_id": self.st["cli"], "lugar_id": self.st["lug"], "titulo": "TEST_Pres QA", "lineas": lineas})
        assert r.status_code == 200
        p = r.json()
        assert p["numero"].startswith(f"P{date.today().year}-")
        assert p["base_imponible"] == 340.0  # 90 + 200 + 50
        assert p["cuota_iva"] == 38.9  # 18.9 + 20
        assert p["total"] == 378.9
        assert len(p["desglose_iva"]) == 3
        self.st["pres"] = p["id"]
        for e in ("presentado", "aprobado"):
            assert s.post(f"{API}/presupuestos/{p['id']}/estado", json={"estado": e}).json()["estado"] == e
        # approved -> read only
        assert s.put(f"{API}/presupuestos/{p['id']}", json={"cliente_id": self.st["cli"], "lineas": lineas}).status_code == 400
        pdf = s.get(f"{API}/presupuestos/{p['id']}/pdf")
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    def test_03_convertir_trabajo(self, s):
        r = s.post(f"{API}/presupuestos/{self.st['pres']}/convertir-trabajo")
        assert r.status_code == 200
        t = r.json()
        assert t["importe_presupuestado"] == 340.0 and t["presupuesto_id"] == self.st["pres"]
        self.st["trab"] = t["id"]
        assert s.post(f"{API}/presupuestos/{self.st['pres']}/convertir-trabajo").status_code == 400
        p = s.get(f"{API}/presupuestos/{self.st['pres']}").json()
        assert p["trabajo_id"] == t["id"]

    def test_04_facturar_presupuesto_borrador(self, s):
        r = s.post(f"{API}/presupuestos/{self.st['pres']}/convertir-factura")
        assert r.status_code == 200
        f = r.json()
        assert f["numero"] is None and f["estado"] == "borrador" and f["trabajo_id"] == self.st["trab"]
        assert f["total"] == 378.9
        self.st["fac"] = f["id"]
        # edit lines in draft
        lineas = s.get(f"{API}/facturas/{f['id']}").json()["lineas"]
        lineas[1]["precio"] = 300
        u = s.put(f"{API}/facturas/{f['id']}", json={"lineas": lineas})
        assert u.status_code == 200 and u.json()["base_imponible"] == 440.0

    def test_05_emitir(self, s):
        prev = s.get(f"{API}/sif/registros").json()
        last_h = prev[0]["Huella"] if prev else ""
        r = s.post(f"{API}/facturas/{self.st['fac']}/emitir", json={})
        assert r.status_code == 200, r.text
        f = r.json()
        assert f["estado"] == "emitida" and f["numero"].startswith(f"F{date.today().year}-")
        reg = f["registros"][0]
        assert reg["HuellaAnterior"] == last_h and len(reg["Huella"]) == 64
        assert "ValidarQR" in f["qr_url"]
        self.st["fac_num"] = f["numero"]
        self.st["fac_total"] = f["total"]
        assert s.put(f"{API}/facturas/{f['id']}", json={"observaciones": "x"}).status_code == 400
        assert s.delete(f"{API}/facturas/{f['id']}").status_code == 400
        assert s.post(f"{API}/facturas/{f['id']}/emitir", json={}).status_code == 400
        pdf = s.get(f"{API}/facturas/{f['id']}/pdf")
        assert pdf.content[:4] == b"%PDF"

    def test_06_correlativo(self, s):
        r = s.post(f"{API}/facturas", json={"cliente_id": self.st["cli"], "lineas": [{"descripcion": "TEST_ord", "cantidad": 1, "precio": 10, "tipo_iva": 21}]})
        fid = r.json()["id"]
        f = s.post(f"{API}/facturas/{fid}/emitir", json={}).json()
        n1 = int(self.st["fac_num"].split("-")[1])
        assert int(f["numero"].split("-")[1]) == n1 + 1
        self.st["fac2"] = fid
        assert f["registros"][0]["HuellaAnterior"] == s.get(f"{API}/facturas/{self.st['fac']}").json()["huella"]

    def test_07_cliente_sin_nif(self, s):
        fid = s.post(f"{API}/facturas", json={"cliente_id": self.st["cli_nonif"], "lineas": [{"descripcion": "TEST_x", "cantidad": 1, "precio": 10, "tipo_iva": 21}]}).json()["id"]
        r = s.post(f"{API}/facturas/{fid}/emitir", json={})
        assert r.status_code == 400 and "NIF" in r.json()["detail"]
        assert s.delete(f"{API}/facturas/{fid}").status_code == 200

    def test_08_cobros(self, s):
        fid, total = self.st["fac"], self.st["fac_total"]
        c1 = s.post(f"{API}/facturas/{fid}/cobros", json={"importe": 100, "forma": "transferencia"})
        assert c1.status_code == 200
        f = s.get(f"{API}/facturas/{fid}").json()
        assert f["estado_cobro"] == "parcial" and f["pendiente"] == round(total - 100, 2)
        c2 = s.post(f"{API}/facturas/{fid}/cobros", json={"importe": 50, "forma": "efectivo"})
        assert c2.status_code == 200
        ex = s.post(f"{API}/facturas/{fid}/cobros", json={"importe": total, "forma": "transferencia"})
        assert ex.status_code == 409 and "saldo a favor" in ex.json()["detail"]
        ok = s.post(f"{API}/facturas/{fid}/cobros", json={"importe": round(total - 150 + 5, 2), "forma": "transferencia", "confirmar_exceso": True})
        assert ok.status_code == 200 and ok.json()["exceso"] == 5.0
        f = s.get(f"{API}/facturas/{fid}").json()
        assert f["estado_cobro"] == "cobrada" and len(f["cobros"]) == 3
        # anular cobro
        assert s.post(f"{API}/cobros/{c2.json()['id']}/anular", json={}).status_code == 400
        assert s.post(f"{API}/cobros/{c2.json()['id']}/anular", json={"motivo": "TEST_error"}).status_code == 200
        f = s.get(f"{API}/facturas/{fid}").json()
        assert f["estado_cobro"] == "parcial"
        sal = s.get(f"{API}/cobros/saldos").json()
        assert set(sal["tramos"]) == {"no_vencido", "d1_30", "d31_60", "d61_90", "d90"}
        assert any(x["cliente_id"] == self.st["cli"] for x in sal["por_cliente"])

    def test_09_anular_factura(self, s):
        # with cobros -> blocked
        assert s.post(f"{API}/facturas/{self.st['fac']}/anular", json={"motivo": "TEST"}).status_code == 400
        assert s.post(f"{API}/facturas/{self.st['fac2']}/anular", json={}).status_code == 400
        r = s.post(f"{API}/facturas/{self.st['fac2']}/anular", json={"motivo": "TEST_error emisión"})
        assert r.status_code == 200 and r.json()["estado"] == "anulada"
        assert any(x["tipo_registro"] == "anulacion" for x in r.json()["registros"])

    def test_10_rectificativa(self, s):
        fid = self.st["fac"]
        assert s.post(f"{API}/facturas/{fid}/rectificar", json={"tipo_rectificativa": "R1", "modo": "I"}).status_code == 400
        r = s.post(f"{API}/facturas/{fid}/rectificar", json={"tipo_rectificativa": "R1", "modo": "I", "motivo": "TEST_error precio"})
        assert r.status_code == 200
        rb = r.json()
        assert rb["clase"] == "rectificativa" and rb["numero"] is None and all(l["cantidad"] < 0 for l in rb["lineas"])
        e = s.post(f"{API}/facturas/{rb['id']}/emitir", json={})
        assert e.status_code == 200, e.text
        assert e.json()["numero"].startswith(f"R{date.today().year}-") and e.json()["total"] < 0
        orig = s.get(f"{API}/facturas/{fid}").json()
        assert any(x["id"] == rb["id"] for x in orig["rectificada_por"])
        # S
        r2 = s.post(f"{API}/facturas/{fid}/rectificar", json={"tipo_rectificativa": "R4", "modo": "S", "motivo": "TEST_sust"})
        assert r2.status_code == 200 and r2.json()["importe_rectificado"]["base"] == orig["base_imponible"]
        s.delete(f"{API}/facturas/{r2.json()['id']}")

    def test_11_trabajo_economia_y_gastos(self, s):
        tid = self.st["trab"]
        g1 = s.post(f"{API}/gastos", json={"fecha": date.today().isoformat(), "concepto": "TEST_material", "total": 121, "tratamiento_iva": "sujeto",
                                             "tipo_iva": 21, "deducible": True, "ambito": "explotacion", "categoria": "materiales",
                                             "trabajo_id": tid, "proveedor_id": self.st["prov"]})
        assert g1.status_code == 200
        g = g1.json()
        assert (g["base"], g["cuota"], g["coste"]) == (100.0, 21.0, 100.0)
        self.st["g1"] = g["id"]
        g2 = s.post(f"{API}/gastos", json={"fecha": date.today().isoformat(), "concepto": "TEST_nodeduc", "total": 121, "tratamiento_iva": "sujeto",
                                             "tipo_iva": 21, "deducible": False, "ambito": "explotacion", "categoria": "materiales",
                                             "presupuesto_id": self.st["pres"], "estado_pago": "pendiente"}).json()
        assert g2["coste"] == 121.0 and g2["iva_no_deducible"] == 21.0 and g2["trabajo_id"] == tid and g2["fecha_pago"] is None
        ex = s.post(f"{API}/calcular" if False else f"{API}/gastos/calcular", json={"total": 50, "tratamiento_iva": "exento"}).json()
        assert ex["base"] == 50 and ex["cuota"] == 0
        isp = s.post(f"{API}/gastos/calcular", json={"total": 100, "tratamiento_iva": "isp", "tipo_iva": 21, "deducible": True}).json()
        assert isp["base"] == 100 and isp["cuota"] == 21 and isp["coste"] == 100
        # central gasto with trabajo_id must be stripped
        gc = s.post(f"{API}/gastos", json={"fecha": date.today().isoformat(), "concepto": "TEST_alquiler", "total": 242, "tratamiento_iva": "sujeto",
                                             "tipo_iva": 21, "deducible": True, "ambito": "central", "categoria": "alquileres", "trabajo_id": tid}).json()
        assert gc["trabajo_id"] is None
        self.st["gc"] = gc["id"]
        assert s.post(f"{API}/gastos", json={"fecha": date.today().isoformat(), "concepto": "TEST_bad", "total": 10, "tratamiento_iva": "sujeto",
                                             "ambito": "central", "categoria": "materiales"}).status_code == 400
        t = s.get(f"{API}/trabajos/{tid}").json()
        eco = t["economia"]
        assert eco["presupuestado"] == 340.0 and eco["facturado"] == 0.0  # 440 emitted - 440 R1 rectificativa (I) linked to same trabajo
        assert eco["gastos_directos"] == 221.0, eco
        assert eco["gastos_pendientes_pago"] == 121.0
        assert all(x["ambito"] != "central" for x in t["gastos"])
        central = s.get(f"{API}/gastos", params={"ambito": "central"}).json()
        assert all(x["ambito"] == "central" for x in central) and any(x["id"] == gc["id"] for x in central)
        # adjunto
        up = s.post(f"{API}/gastos/{g['id']}/adjuntos", files={"file": ("TEST_ticket.pdf", io.BytesIO(b"%PDF-1.4 test"), "application/pdf")})
        assert up.status_code == 200
        assert s.get(f"{API}/archivos/{up.json()['id']}").content.startswith(b"%PDF")
        # anular
        assert s.post(f"{API}/gastos/{g2['id']}/anular", json={"motivo": "TEST"}).status_code == 200
        assert s.get(f"{API}/trabajos/{tid}").json()["economia"]["gastos_directos"] == 100.0

    def test_12_contratos(self, s):
        d = date.today()
        m = d.month - 3
        y = d.year + (m - 1) // 12
        m = (m - 1) % 12 + 1
        r = s.post(f"{API}/contratos", json={"cliente_id": self.st["cli"], "lugar_id": self.st["lug"], "concepto": "TEST_Limpieza mensual",
                                              "precio": 300, "tipo_iva": 21, "periodicidad": "mensual", "fecha_inicio": f"{y}-{m:02d}-01"})
        assert r.status_code == 200
        cid = r.json()["id"]
        self.st["contrato"] = cid
        props = [p for p in s.get(f"{API}/contratos-propuestas").json() if p["contrato_id"] == cid]
        assert len(props) == 4
        per = props[0]["periodo"]
        b = s.post(f"{API}/contratos/{cid}/generar-borrador", json={"periodo": per})
        assert b.status_code == 200 and b.json()["estado"] == "borrador" and b.json()["numero"] is None
        assert s.post(f"{API}/contratos/{cid}/generar-borrador", json={"periodo": per}).status_code == 400
        s.post(f"{API}/facturas/{b.json()['id']}/emitir", json={})
        props = [p["periodo"] for p in s.get(f"{API}/contratos-propuestas").json() if p["contrato_id"] == cid]
        assert per not in props and len(props) == 3

    def test_13_dashboard_busqueda(self, s):
        d = date.today()
        r = s.get(f"{API}/dashboard", params={"desde": d.replace(day=1).isoformat(), "hasta": d.isoformat()})
        assert r.status_code == 200
        k = r.json()
        for key in ("facturado", "cobros", "pendiente_cobro", "gastos_explotacion", "gastos_central", "personal", "resultado"):
            assert key in k
        assert k["personal"] == 0
        ev = s.get(f"{API}/dashboard/evolucion").json()
        assert len(ev) == 12
        res = s.get(f"{API}/buscar", params={"q": "TEST_"}).json()
        tipos = {x["tipo"] for x in res}
        assert {"Cliente", "Presupuesto", "Trabajo", "Factura"} <= tipos, tipos

    def test_14_sif(self, s):
        v = s.post(f"{API}/sif/verificar").json()
        assert v["integra"] is True, v["errores"]
        assert len(s.get(f"{API}/sif/exportar").json()["registros"]) == v["registros"]
        assert s.get(f"{API}/auditoria").status_code == 200


# ---- Roles: consulta/editor ----
class TestRoles:
    def test_consulta_editor(self, s):
        import uuid
        suf = uuid.uuid4().hex[:6]
        for rol in ("consulta", "editor"):
            r = s.post(f"{API}/auth/usuarios", json={"username": f"test_{rol}_{suf}", "nombre": f"TEST_{rol}", "rol": rol, "password": "Test1234!"})
            assert r.status_code == 200
        tc = login(f"test_consulta_{suf}", "Test1234!").json()["token"]
        h = {"Authorization": f"Bearer {tc}"}
        assert requests.get(f"{API}/m/clientes", headers=h).status_code == 200
        assert requests.post(f"{API}/m/clientes", json={"nombre": "TEST_no"}, headers=h).status_code == 403
        assert requests.post(f"{API}/gastos", json={}, headers=h).status_code == 403
        assert requests.get(f"{API}/auth/usuarios", headers=h).status_code == 403
        te = login(f"test_editor_{suf}", "Test1234!").json()["token"]
        he = {"Authorization": f"Bearer {te}"}
        assert requests.get(f"{API}/backups", headers=he).status_code == 403
        r = requests.post(f"{API}/m/catalogo", json={"descripcion": "TEST_editor item"}, headers=he)
        assert r.status_code == 200
        requests.delete(f"{API}/m/catalogo/{r.json()['id']}", headers=he)
        # deactivate test users
        for u in s.get(f"{API}/auth/usuarios").json():
            if u["username"].endswith(suf):
                s.put(f"{API}/auth/usuarios/{u['id']}", json={"username": u["username"], "nombre": u["nombre"], "rol": u["rol"], "activo": False})


# ---- Backups (no restore here) ----
class TestBackups:
    def test_backup_verify(self, s):
        r = s.post(f"{API}/backups", json={"nota": "TEST_backup"})
        assert r.status_code == 200
        b = r.json()
        v = s.post(f"{API}/backups/{b['id']}/verificar").json()
        assert v["ok"] is True
        assert s.post(f"{API}/backups/{b['id']}/restaurar", json={"confirmacion": "no"}).status_code == 400
        assert "facturas_posteriores" in s.get(f"{API}/backups/{b['id']}/impacto").json()
