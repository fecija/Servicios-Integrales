# Regression suite: Fase 3 PERSONAL - trabajadores, asignaciones, costes mensuales/cierre/reapertura, informe, permisos datos sensibles,
# integración con economía de trabajo y dashboard. Run with: pytest tests/test_personal.py -n 0
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
SUF = uuid.uuid4().hex[:6]
M1, M2, M3 = "2027-03", "2027-04", "2027-05"
ST = {}


def login(u, p):
    r = requests.post(f"{API}/auth/login", json={"username": u, "password": p})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s


@pytest.fixture(scope="module")
def s():
    return login("admin", "Admin1234!")


def linea(data, tid):
    return next((x for x in data["lineas"] if x["trabajador_id"] == tid), None)


def W(**kw):
    base = {"nombre": f"TEST_W{SUF}", "apellidos": "Prueba", "fecha_alta": "2027-03-01", "ambito": "explotacion",
            "salario_bruto": 1500, "complementos": 100, "otros_conceptos": 0, "ss_porcentaje": "", "asignaciones": []}
    base.update(kw)
    return base


class TestPersonalFlow:
    # setup: trabajos destino
    def test_00_setup(self, s):
        assert float(s.get(f"{API}/empresa").json().get("ss_porcentaje")) == 31.5
        cli = s.get(f"{API}/m/clientes").json()[0]["id"]
        for k in ("t1", "t2", "t3"):
            r = s.post(f"{API}/trabajos", json={"cliente_id": cli, "titulo": f"TEST_{k}_{SUF}"})
            assert r.status_code == 200, r.text
            ST[k] = r.json()["id"]

    # worker cost formula with general SS and exclusive assignment
    def test_01_exclusiva_general_ss(self, s):
        r = s.post(f"{API}/personal/trabajadores", json=W(nombre=f"TEST_Excl{SUF}", asignaciones=[
            {"destino_tipo": "trabajo", "destino_id": ST["t1"], "modo": "porcentaje", "valor": 100}]))
        assert r.status_code == 200, r.text
        ST["w1"] = r.json()["id"]
        g = s.get(f"{API}/personal/trabajadores/{ST['w1']}").json()
        assert g["tipo_asignacion"] == "exclusiva"
        assert g["coste_estimado"]["ss_porcentaje"] == 31.5 and g["coste_estimado"]["coste_total"] == 2104.0

    # SS override 30 + compartida 50/50
    def test_02_compartida_ss_override(self, s):
        r = s.post(f"{API}/personal/trabajadores", json=W(nombre=f"TEST_Comp{SUF}", ss_porcentaje=30, asignaciones=[
            {"destino_tipo": "trabajo", "destino_id": ST["t2"], "modo": "porcentaje", "valor": 50},
            {"destino_tipo": "trabajo", "destino_id": ST["t3"], "modo": "porcentaje", "valor": 50}]))
        assert r.status_code == 200, r.text
        ST["w2"] = r.json()["id"]
        g = s.get(f"{API}/personal/trabajadores/{ST['w2']}").json()
        assert g["tipo_asignacion"] == "compartida"
        assert g["coste_estimado"]["ss_porcentaje"] == 30 and g["coste_estimado"]["coste_total"] == 2080.0

    # % + € mixed and none
    def test_03_mixed_and_none(self, s):
        r = s.post(f"{API}/personal/trabajadores", json=W(nombre=f"TEST_Mix{SUF}", asignaciones=[
            {"destino_tipo": "trabajo", "destino_id": ST["t2"], "modo": "porcentaje", "valor": 40},
            {"destino_tipo": "trabajo", "destino_id": ST["t3"], "modo": "importe", "valor": 500}]))
        assert r.status_code == 200, r.text
        ST["w4"] = r.json()["id"]
        assert s.get(f"{API}/personal/trabajadores/{ST['w4']}").json()["tipo_asignacion"] == "compartida"
        r = s.post(f"{API}/personal/trabajadores", json=W(nombre=f"TEST_None{SUF}"))
        ST["w3"] = r.json()["id"]
        assert s.get(f"{API}/personal/trabajadores/{ST['w3']}").json()["tipo_asignacion"] == "sin_imputar"

    # validation errors
    def test_04_validation(self, s):
        r = s.post(f"{API}/personal/trabajadores", json=W(asignaciones=[
            {"destino_tipo": "trabajo", "destino_id": ST["t2"], "modo": "porcentaje", "valor": 60},
            {"destino_tipo": "trabajo", "destino_id": ST["t3"], "modo": "porcentaje", "valor": 50}]))
        assert r.status_code == 400 and "supera" in r.json()["detail"]
        r = s.post(f"{API}/personal/trabajadores", json=W(asignaciones=[
            {"destino_tipo": "trabajo", "destino_id": ST["t2"], "modo": "importe", "valor": 2500}]))
        assert r.status_code == 400 and "superan" in r.json()["detail"]
        r = s.post(f"{API}/personal/trabajadores", json=W(ambito="central", asignaciones=[
            {"destino_tipo": "trabajo", "destino_id": ST["t2"], "modo": "porcentaje", "valor": 100}]))
        assert r.status_code == 400 and "CENTRAL" in r.json()["detail"]
        r = s.post(f"{API}/personal/trabajadores", json=W(fecha_baja="2027-01-01"))
        assert r.status_code == 400

    # central + baja worker
    def test_05_central_and_baja(self, s):
        r = s.post(f"{API}/personal/trabajadores", json=W(nombre=f"TEST_Cen{SUF}", ambito="central", salario_bruto=1000, complementos=0))
        assert r.status_code == 200
        ST["wc"] = r.json()["id"]
        r = s.post(f"{API}/personal/trabajadores", json=W(nombre=f"TEST_Baja{SUF}", fecha_alta="2027-01-01", fecha_baja="2027-02-15"))
        assert r.status_code == 200
        ST["wb"] = r.json()["id"]

    # month listing respects alta/baja
    def test_06_month_lines(self, s):
        d = s.get(f"{API}/personal/periodos/{M1}").json()
        assert d["cierre"]["estado"] == "abierto"
        for k in ("w1", "w2", "w3", "w4", "wc"):
            assert linea(d, ST[k]), k
        assert linea(d, ST["wb"]) is None
        d2 = s.get(f"{API}/personal/periodos/2027-02").json()
        assert linea(d2, ST["wb"]) and linea(d2, ST["w1"]) is None
        l4 = linea(d, ST["w4"])
        assert l4["imputado"] == round(2104 * 0.4 + 500, 2) and l4["no_imputado"] == round(2104 - 2104 * 0.4 - 500, 2)
        lc = linea(d, ST["wc"])
        assert lc["imputado"] == 0 and lc["no_imputado"] == 0 and lc["coste_total"] == 1315.0

    # monthly variables only affect that month
    def test_07_update_linea(self, s):
        r = s.put(f"{API}/personal/periodos/{M1}/lineas/{ST['w1']}", json={"horas_extra_horas": 5, "horas_extra_importe": 100, "otros_variables": 50, "ss_porcentaje": 25})
        assert r.status_code == 200, r.text
        l1 = linea(s.get(f"{API}/personal/periodos/{M1}").json(), ST["w1"])
        assert l1["base"] == 1750 and l1["ss_porcentaje"] == 25 and l1["coste_total"] == 2187.5 and l1["imputado"] == 2187.5
        assert linea(s.get(f"{API}/personal/periodos/{M2}").json(), ST["w1"])["coste_total"] == 2104.0

    # lowering month SS so that fixed € assignment exceeds -> 400
    def test_08_linea_imputacion_exceso(self, s):
        r = s.put(f"{API}/personal/periodos/{M1}/lineas/{ST['w4']}", json={"ss_porcentaje": 0, "otros_variables": -1500})
        assert r.status_code == 400

    # trabajo economia includes personal; dashboard
    def test_09_economia_dashboard(self, s):
        e = s.get(f"{API}/trabajos/{ST['t1']}").json()["economia"]
        assert e["personal"] == round(2187.5 + 2104, 2)
        assert e["resultado"] == round(e["facturado"] - e["gastos_directos"] - e["personal"], 2)
        d = s.get(f"{API}/personal/periodos/{M1}").json()["totales"]
        db_ = s.get(f"{API}/dashboard", params={"desde": f"{M1}-01", "hasta": f"{M1}-31"}).json()
        assert db_["personal"] == d["explotacion"] and db_["personal_central"] == d["central"]
        assert db_["resultado"] == round(db_["facturado"] - db_["gastos_explotacion"] - db_["personal"] - db_["gastos_central"], 2)

    # close -> frozen snapshot
    def test_10_cerrar_snapshot(self, s):
        r = s.post(f"{API}/personal/periodos/{M1}/cerrar")
        assert r.status_code == 200 and r.json()["estado"] == "cerrado"
        assert s.post(f"{API}/personal/periodos/{M1}/cerrar").status_code == 400
        assert s.put(f"{API}/personal/periodos/{M1}/lineas/{ST['w1']}", json={"horas_extra_importe": 1}).status_code == 400
        g = s.get(f"{API}/personal/trabajadores/{ST['w1']}").json()
        g["salario_bruto"] = 2000
        assert s.put(f"{API}/personal/trabajadores/{ST['w1']}", json=g).status_code == 200
        d = s.get(f"{API}/personal/periodos/{M1}").json()
        assert d["cierre"]["estado"] == "cerrado" and linea(d, ST["w1"])["coste_total"] == 2187.5
        assert linea(s.get(f"{API}/personal/periodos/{M3}").json(), ST["w1"])["coste_total"] == round(2100 * 1.315, 2)

    # informe
    def test_11_informe(self, s):
        r = s.get(f"{API}/personal/informe", params={"desde": M1, "hasta": M3})
        assert r.status_code == 200
        d = r.json()
        assert M1 not in d["periodos_abiertos"] and M3 in d["periodos_abiertos"]
        t1 = next(x for x in d["por_trabajador"] if x["trabajador_id"] == ST["w1"])
        assert t1["meses"] == 3 and t1["coste_total"] == round(2187.5 + 2104 + 2761.5, 2)
        assert {m["periodo"] for m in d["por_mes"]} >= {M1, M2, M3}
        assert any(x["destino_nombre"].endswith(f"TEST_t1_{SUF}") for x in d["por_destino"])
        rs = d["resumen"]
        assert rs["coste_total"] == round(rs["explotacion_total"] + rs["central_total"], 2)
        assert round(rs["explotacion_exclusivo"] + rs["explotacion_compartido"] + rs["explotacion_no_imputado"], 2) == rs["explotacion_total"]

    # reabrir requires admin + motivo
    def test_12_reabrir(self, s):
        assert s.post(f"{API}/personal/periodos/{M1}/reabrir", json={}).status_code == 400
        assert s.post(f"{API}/personal/periodos/{M1}/reabrir", json={"motivo": ""}).status_code == 400
        r = s.post(f"{API}/personal/periodos/{M1}/reabrir", json={"motivo": "TEST corrección"})
        assert r.status_code == 200 and r.json()["estado"] == "abierto" and r.json()["reaperturas"][-1]["motivo"] == "TEST corrección"

    # invalid periodo
    def test_13_periodo_invalido(self, s):
        assert s.get(f"{API}/personal/periodos/2027-13").status_code == 400
        assert s.get(f"{API}/personal/informe", params={"desde": "x", "hasta": M1}).status_code == 400

    # permissions on sensitive data
    def test_14_permisos(self, s):
        uname, pw = f"test_pers_ed_{SUF}", "Test1234!"
        r = s.post(f"{API}/auth/usuarios", json={"username": uname, "nombre": "TEST editor", "rol": "editor", "password": pw, "ver_datos_sensibles": False})
        assert r.status_code == 200, r.text
        ST["uid"] = r.json()["id"]
        e = login(uname, pw)
        assert e.get(f"{API}/personal/periodos/{M1}").status_code == 403
        assert e.get(f"{API}/personal/informe", params={"desde": M1, "hasta": M1}).status_code == 403
        assert e.get(f"{API}/personal/trabajadores/{ST['w1']}").status_code == 403
        assert e.post(f"{API}/personal/trabajadores", json=W()).status_code == 403
        lst = e.get(f"{API}/personal/trabajadores").json()
        assert lst and all("salario_bruto" not in x and "nif" not in x and "coste_estimado" not in x for x in lst)
        r = s.put(f"{API}/auth/usuarios/{ST['uid']}", json={"username": uname, "nombre": "TEST editor", "rol": "editor", "ver_datos_sensibles": True})
        assert r.status_code == 200, r.text
        assert e.get(f"{API}/personal/periodos/{M1}").status_code == 200
        assert e.post(f"{API}/personal/periodos/{M1}/reabrir", json={"motivo": "x"}).status_code == 403

    # cleanup: deactivate test user, set baja on test workers (no delete endpoint), annul test trabajos
    def test_99_cleanup(self, s):
        if ST.get("uid"):
            s.put(f"{API}/auth/usuarios/{ST['uid']}", json={"username": f"test_pers_ed_{SUF}", "nombre": "TEST editor", "rol": "editor", "activo": False})
