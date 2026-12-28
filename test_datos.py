"""Reglas de roles y permisos (docs/superpowers/specs/2026-12-28-roles-design.md)."""
import base64
import io
import json
import os
import secrets
import threading
import urllib.error
import urllib.request

import pytest
from PIL import Image

import almacen
import app
import datos
from datos import Error

CLAVE = "clave-de-prueba-123"


def foto():
    b = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = "camara-secreta"
    Image.new("RGB", (400, 300), (100, 100, 100)).save(b, "JPEG", exif=exif)
    return base64.b64encode(b.getvalue()).decode()


BD = os.environ.get("SIVIA_PRUEBAS_BD")   # opcional: repite las pruebas contra PostgreSQL


@pytest.fixture
def p(tmp_path):
    if not BD:
        yield datos.Plataforma(tmp_path)
        return
    esquema = f"sivia_pruebas_{secrets.token_hex(4)}"
    plataforma = datos.Plataforma(tmp_path, BD, esquema=esquema)
    try:
        yield plataforma
    finally:
        plataforma.borrar_esquema_de_pruebas()


@pytest.fixture
def ana(p):
    return p.registrar("Ana", "ana@ejemplo.test", CLAVE)


def constructora(p, n=1, verificar=True, municipios="Zapopan, Tonalá"):
    u = p.alta_constructora(f"Obras {n}", "Jalisco", municipios, "3300000000", f"Dueño {n}", f"dueno{n}@ejemplo.test", CLAVE)
    if verificar:
        p.verificar(u["empresa_id"])
    return p.usuario(u["id"])


def supervisor(p, dueno, correo="sup@ejemplo.test"):
    return p.agregar_personal(dueno, "Sam", correo, CLAVE)


def dano(p, u, tipo="Grieta", **k):
    return p.guardar_dano(u, {"dano": tipo, "donde": "Calle Falsa 123, muro de la sala", "estado": "Jalisco",
                              "municipio": "Zapopan", "foto": foto(), **k})


def pedir(p, ana, d, dueno, **k):
    return p.accion(ana, d["id"], "pedir", {"empresa_id": dueno["empresa_id"], "telefono": "3311112222",
                                            "acepto": True, **k})


# --- cuentas ---
def test_entrar_con_clave_correcta_y_no_con_otra(p, ana):
    assert p.entrar("ANA@ejemplo.test", CLAVE)["id"] == ana["id"]
    with pytest.raises(Error):
        p.entrar("ana@ejemplo.test", "otra-clave-000")


def test_cinco_fallos_bloquean_la_cuenta_un_rato(p, ana):
    for _ in range(5):
        with pytest.raises(Error):
            p.entrar("ana@ejemplo.test", "mala-clave-000")
    with pytest.raises(Error) as e:
        p.entrar("ana@ejemplo.test", CLAVE)
    assert e.value.codigo == 429


def test_la_sesion_identifica_y_salir_la_borra(p, ana):
    t = p.abrir_sesion(ana)
    assert p.de_sesion(t)["id"] == ana["id"]
    p.cerrar_sesion(t)
    assert p.de_sesion(t) is None


def test_no_acepta_claves_cortas_ni_correos_repetidos(p, ana):
    with pytest.raises(Error):
        p.registrar("B", "b@ejemplo.test", "corta")
    with pytest.raises(Error):
        p.registrar("B", "Ana@Ejemplo.test", CLAVE)


def test_la_respuesta_nunca_lleva_la_clave(p, ana):
    assert "hash" not in ana


# --- particular ---
def test_particular_solo_ve_lo_suyo(p, ana):
    d = dano(p, ana)
    beto = p.registrar("Beto", "beto@ejemplo.test", CLAVE)
    assert [x["id"] for x in p.lista_danos(ana)] == [d["id"]] and p.lista_danos(beto) == []
    with pytest.raises(Error) as e:
        p.accion(beto, d["id"], "medida", {"mm": 2})
    assert e.value.codigo == 404
    assert not p.puede_ver_archivo(beto, d["foto"]) and p.puede_ver_archivo(ana, d["foto"])


def test_la_foto_se_guarda_sin_metadatos(p, ana, tmp_path):
    d = dano(p, ana)
    with Image.open(tmp_path / "archivos" / d["foto"]) as im:
        assert not im.getexif()


def test_visitante_no_guarda(p):
    with pytest.raises(Error) as e:
        dano(p, None)
    assert e.value.codigo == 401


def test_medidas_solo_en_grietas(p, ana):
    g = dano(p, ana)
    assert p.accion(ana, g["id"], "medida", {"mm": 1.5})["medidas"][0]["mm"] == 1.5
    b = dano(p, ana, "Bache")
    with pytest.raises(Error):
        p.accion(ana, b["id"], "medida", {"mm": 1})


# --- solicitudes ---
def test_constructora_sin_verificar_no_aparece_ni_recibe(p, ana):
    d0 = constructora(p, verificar=False)
    assert p.constructoras("Jalisco", "Zapopan") == []
    with pytest.raises(Error):
        pedir(p, ana, dano(p, ana), d0)


def test_solo_salen_las_de_la_zona(p):
    constructora(p, 1)
    constructora(p, 2, municipios="Tepatitlán")
    assert [c["nombre"] for c in p.constructoras("Jalisco", "zapopan")] == ["Obras 1"]


def test_vialidad_no_se_pide_a_constructora(p, ana):
    d0 = constructora(p)
    with pytest.raises(Error):
        pedir(p, ana, dano(p, ana, "Bache"), d0)


def test_solo_la_elegida_ve_la_solicitud_y_sin_datos_hasta_aceptar(p, ana):
    d1, d2 = constructora(p, 1), constructora(p, 2)
    d = dano(p, ana)
    assert p.lista_danos(d1) == []
    pedir(p, ana, d, d1)
    assert p.lista_danos(d2) == []
    visto = p.lista_danos(d1)[0]
    assert visto["telefono"] is None and visto["donde"] is None and visto["municipio"] == "Zapopan"
    visto = p.accion(d1, d["id"], "aceptar", {})
    assert visto["telefono"] == "3311112222" and visto["donde"].startswith("Calle Falsa")


def test_recorrido_completo(p, ana):
    d0 = constructora(p)
    sam = supervisor(p, d0)
    d = dano(p, ana)
    pedir(p, ana, d, d0)
    p.accion(sam, d["id"], "aceptar", {})
    p.accion(sam, d["id"], "urgencia", {"urgencia": "urgente"})
    assert p.accion(sam, d["id"], "cotizar", {"monto": 8500, "dias": 4})["paso"] == "cotizado"
    assert p.accion(ana, d["id"], "contratar", {})["paso"] == "contratado"
    with pytest.raises(Error):
        p.accion(sam, d["id"], "atender", {})            # exige foto del después
    assert p.accion(sam, d["id"], "atender", {"foto": foto()})["foto_despues"]
    assert p.accion(sam, d["id"], "cerrar", {})["paso"] == "cerrado"


def test_el_particular_no_hace_cosas_de_supervisor_ni_al_reves(p, ana):
    d0 = constructora(p)
    d = dano(p, ana)
    pedir(p, ana, d, d0)
    for accion, cuerpo in (("aceptar", {}), ("cotizar", {"monto": 1, "dias": 1}), ("urgencia", {"urgencia": "espera"})):
        with pytest.raises(Error) as e:
            p.accion(ana, d["id"], accion, cuerpo)
        assert e.value.codigo == 403
    p.accion(d0, d["id"], "aceptar", {})
    p.accion(d0, d["id"], "cotizar", {"monto": 100, "dias": 1})
    with pytest.raises(Error) as e:
        p.accion(d0, d["id"], "contratar", {})
    assert e.value.codigo == 403


def test_rechazar_pide_motivo_y_quita_el_acceso(p, ana):
    d0 = constructora(p)
    d = dano(p, ana)
    pedir(p, ana, d, d0)
    with pytest.raises(Error):
        p.accion(d0, d["id"], "rechazar", {"motivo": " "})
    p.accion(d0, d["id"], "rechazar", {"motivo": "Fuera de zona"})
    assert p.lista_danos(d0) == [] and p.lista_danos(ana)[0]["motivo"] == "Fuera de zona"
    assert not p.puede_ver_archivo(d0, d["foto"])


def test_el_plano_solo_se_comparte_si_se_adjunta(p, ana):
    d0 = constructora(p)
    plano = p.guardar_plano(ana, {"nombre": "Casa", "imagen": foto()})
    d = dano(p, ana)
    pedir(p, ana, d, d0)
    assert p.lista_planos(d0) == [] and not p.puede_ver_archivo(d0, plano["archivo"])
    p.accion(d0, d["id"], "rechazar", {"motivo": "x"})
    pedir(p, ana, d, d0, plano_id=plano["id"])
    assert [x["id"] for x in p.lista_planos(d0)] == [plano["id"]]
    with pytest.raises(Error):                              # lo ve, pero no lo modifica
        p.marcar_plano(d0, plano["id"], [])


def test_no_se_adjunta_un_plano_ajeno(p, ana):
    d0 = constructora(p)
    beto = p.registrar("Beto", "beto@ejemplo.test", CLAVE)
    ajeno = p.guardar_plano(beto, {"nombre": "x", "imagen": foto()})
    with pytest.raises(Error):
        pedir(p, ana, dano(p, ana), d0, plano_id=ajeno["id"])


def test_marcas_de_plano_se_validan(p, ana):
    pl = p.guardar_plano(ana, {"nombre": "Casa", "imagen": foto()})
    m = [{"t": "circulo", "dano": "Grieta", "nota": "muro", "p": [[.1, .1], [.2, .2]]}]
    assert p.marcar_plano(ana, pl["id"], m)["marcas"] == m
    for mala in ([{**m[0], "t": "x"}], [{**m[0], "dano": "x"}], [{**m[0], "p": [[9, 9]]}], "no"):
        with pytest.raises(Error):
            p.marcar_plano(ana, pl["id"], mala)


# --- constructora ---
def test_solo_el_dueno_administra_personal_y_empresa(p, ana):
    d0 = constructora(p)
    sam = supervisor(p, d0)
    for u in (sam, ana):
        with pytest.raises(Error) as e:
            p.agregar_personal(u, "X", "x@ejemplo.test", CLAVE)
        assert e.value.codigo == 403
        with pytest.raises(Error):
            p.editar_empresa(u, "Tonalá", "3300000000")


def test_dar_de_baja_corta_la_sesion(p):
    d0 = constructora(p)
    sam = supervisor(p, d0)
    t = p.abrir_sesion(sam)
    p.activar_personal(d0, sam["id"], False)
    assert p.de_sesion(t) is None
    with pytest.raises(Error):
        p.entrar("sup@ejemplo.test", CLAVE)


def test_un_dueno_no_da_de_baja_personal_ajeno(p):
    d1, d2 = constructora(p, 1), constructora(p, 2)
    sam = supervisor(p, d1)
    with pytest.raises(Error) as e:
        p.activar_personal(d2, sam["id"], False)
    assert e.value.codigo == 404


def test_obras_y_sus_danos_son_de_la_empresa(p, ana):
    d1, d2 = constructora(p, 1), constructora(p, 2)
    obra = p.crear_obra(d1, "Av. Central", "Zapopan")
    d = dano(p, d1, "Bache", obra_id=obra["id"])          # vialidad sí, dentro de su obra
    assert [x["id"] for x in p.lista_danos(d1)] == [d["id"]]
    assert p.lista_danos(d2) == [] and p.lista_danos(ana) == [] and p.lista_obras(d2) == []
    with pytest.raises(Error):
        dano(p, d2, obra_id=obra["id"])
    assert p.accion(d1, d["id"], "atender", {"foto": foto()})["paso"] == "atendido"


def test_bitacora_es_del_dueno_y_de_su_empresa(p):
    d1, d2 = constructora(p, 1), constructora(p, 2)
    p.crear_obra(d1, "Obra", "Zapopan")
    assert any("obra" in x["accion"] for x in p.bitacora(d1)) and not any("obra" in x["accion"] for x in p.bitacora(d2))
    with pytest.raises(Error):
        p.bitacora(supervisor(p, d1))


# --- calle ---
def test_yo_tambien_lo_vi_cuenta_una_vez_y_no_revela_datos(p, ana):
    dano(p, ana, "Bache")
    beto = p.registrar("Beto", "beto@ejemplo.test", CLAVE)
    assert p.repetidos(beto, "Bache", "Jalisco", "zapopan") == 1
    assert p.sumar_testigo(beto, "Bache", "Jalisco", "Zapopan") == 2
    assert p.sumar_testigo(beto, "Bache", "Jalisco", "Zapopan") == 2
    assert p.lista_danos(beto) == []


def test_recorrido_de_calle(p, ana):
    b = dano(p, ana, "Bache")
    assert p.accion(ana, b["id"], "entregar", {})["paso"] == "entregado"
    assert p.accion(ana, b["id"], "atender", {})["paso"] == "atendido"


# --- servidor ---
@pytest.fixture
def url(tmp_path):
    s = app.crear_servidor(tmp_path, puerto=0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()
    s.server_close()


def http(url, cuerpo=None, cookie="", tipo="application/json"):
    req = urllib.request.Request(url, data=None if cuerpo is None else json.dumps(cuerpo).encode(),
                                 headers={"Content-Type": tipo, "Cookie": cookie})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def test_http_registro_cookie_segura_y_fotos_privadas(url):
    c, _, h = http(f"{url}/api/registro", {"nombre": "Ana", "correo": "a@ejemplo.test", "clave": CLAVE})
    galleta = h["Set-Cookie"]
    assert c == 200 and "HttpOnly" in galleta and "SameSite=Strict" in galleta
    cookie = galleta.split(";")[0]
    c, cuerpo, _ = http(f"{url}/api/danos", {"dano": "Grieta", "donde": "sala", "estado": "Jalisco",
                                            "municipio": "Zapopan", "foto": foto()}, cookie)
    nombre = json.loads(cuerpo)["foto"]
    assert c == 200
    assert http(f"{url}/archivos/{nombre}", cookie=cookie)[0] == 200
    assert http(f"{url}/archivos/{nombre}")[0] == 404
    assert http(f"{url}/api/danos")[0] == 401


def test_http_rechaza_otros_sitios_y_archivos_del_codigo(url):
    cuerpo = {"nombre": "Ana", "correo": "a@ejemplo.test", "clave": CLAVE}
    assert http(f"{url}/api/registro", cuerpo, tipo="text/plain")[0] == 415
    assert http(f"{url}/datos.py")[0] == 404
    assert http(f"{url}/archivos/..%2Fsivia.db")[0] == 404
    assert "Content-Security-Policy" in http(url)[2]


# --- detector de calle ---
def test_cada_clase_del_detector_de_calle_tiene_su_dano():
    import inferencia
    assert set(app.CLASE_A_DANO) == set(inferencia.ETIQUETAS)
    assert all(datos.DANOS[d][1] == "vial" for d in app.CLASE_A_DANO.values())


def test_http_visitante_puede_analizar_una_foto(url):
    c, cuerpo, _ = http(f"{url}/api/detectar", {"foto": foto()})
    assert c == 200 and json.loads(cuerpo) == {"disponible": True, "hallazgos": []}


def test_http_datos_con_tipos_raros_responden_400(url):
    _, _, h = http(f"{url}/api/registro", {"nombre": "Ana", "correo": "a@ejemplo.test", "clave": CLAVE})
    cookie = h["Set-Cookie"].split(";")[0]
    _, cuerpo, _ = http(f"{url}/api/danos", {"dano": "Grieta", "donde": "sala", "estado": "Jalisco",
                                            "municipio": "Zapopan", "foto": foto()}, cookie)
    rid = json.loads(cuerpo)["id"]
    for raro in ({"a": 1}, [1], 10 ** 30):
        assert http(f"{url}/api/danos/{rid}/pedir", {"empresa_id": raro}, cookie)[0] == 400


def test_http_sirve_el_logo(url):
    for ruta in ("/logo.png", "/icono.png"):
        with urllib.request.urlopen(url + ruta) as r:
            assert r.headers["Content-Type"] == "image/png" and r.read(4) == b"\x89PNG"


class S3Falso:
    def __init__(self):
        self.objetos = {}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objetos[Bucket, Key] = Body

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objetos[Bucket, Key])}


def test_las_fotos_van_y_vuelven_del_bucket_sin_tocar_el_disco(tmp_path):
    s3 = S3Falso()
    p = datos.Plataforma(tmp_path, almacen=almacen.S3(s3, "img", "sivia/"))
    ana = p.registrar("Ana", "ana@ejemplo.test", CLAVE)
    d = dano(p, ana)
    assert list(s3.objetos) == [("img", f"sivia/{d['foto']}")]
    assert p.leer_archivo(d["foto"])[:2] == b"\xff\xd8"
    assert not list(tmp_path.rglob("*.jpg"))


def test_publicada_la_cookie_es_segura_y_solo_acepta_su_dominio(tmp_path, monkeypatch):
    monkeypatch.setenv("SIVIA_DOMINIOS", "sivia.ejemplo.test")
    s = app.crear_servidor(tmp_path, puerto=0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{s.server_address[1]}"

        def pide(host):
            req = urllib.request.Request(f"{base}/api/registro", data=json.dumps(
                {"nombre": "Ana", "correo": f"{len(host)}@ejemplo.test", "clave": CLAVE}).encode(),
                headers={"Content-Type": "application/json", "Host": host})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, r.headers["Set-Cookie"]
            except urllib.error.HTTPError as e:
                return e.code, None

        codigo, galleta = pide("sivia.ejemplo.test")
        assert codigo == 200 and "; Secure" in galleta
        assert pide("otro.ejemplo.test")[0] == 403
    finally:
        s.shutdown()
        s.server_close()
