"""Reglas de roles y permisos (docs/superpowers/specs/2026-12-28-roles-design.md)."""
import base64
import io
import json
import sqlite3
import os
import re
import secrets
import threading
import urllib.error
import urllib.request

import pytest
from PIL import Image

import almacen
import app
import correo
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
        yield con_buzon(datos.Plataforma(tmp_path))
        return
    esquema = f"sivia_pruebas_{secrets.token_hex(4)}"
    plataforma = datos.Plataforma(tmp_path, BD, esquema=esquema)
    try:
        yield con_buzon(plataforma)
    finally:
        plataforma.borrar_esquema_de_pruebas()


def con_buzon(p):
    p.buzon = []
    p.enviar = lambda para, asunto, texto: p.buzon.append((para, texto))
    return p


def codigo(buzon):
    return re.search(r"\b\d{6}\b", buzon[-1][1]).group()


def persona(p, nombre="Ana", correo="ana@ejemplo.test"):
    """Cuenta personal ya confirmada."""
    u = p.registrar(nombre, correo, CLAVE, acepta_aviso=True)
    return p.confirmar(u, codigo(p.buzon))


@pytest.fixture
def ana(p):
    return persona(p)


def constructora(p, n=1, verificar=True, municipios="Zapopan, Tonalá"):
    u = p.alta_constructora(f"Obras {n}", "Jalisco", municipios, "3300000000", f"Dueño {n}", f"dueno{n}@ejemplo.test", CLAVE, acepta_aviso=True)
    p.confirmar(u, codigo(p.buzon))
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
        p.registrar("B", "b@ejemplo.test", "corta", acepta_aviso=True)
    with pytest.raises(Error):
        p.registrar("B", "Ana@Ejemplo.test", CLAVE, acepta_aviso=True)


def test_la_respuesta_nunca_lleva_la_clave(p, ana):
    assert "hash" not in ana


# --- particular ---
def test_particular_solo_ve_lo_suyo(p, ana):
    d = dano(p, ana)
    beto = persona(p, "Beto", "beto@ejemplo.test")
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
    beto = persona(p, "Beto", "beto@ejemplo.test")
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
    beto = persona(p, "Beto", "beto@ejemplo.test")
    assert p.repetidos(beto, "Bache", "Jalisco", "zapopan") == 1
    assert p.sumar_testigo(beto, "Bache", "Jalisco", "Zapopan") == 2
    assert p.sumar_testigo(beto, "Bache", "Jalisco", "Zapopan") == 2
    assert p.lista_danos(beto) == []


def test_recorrido_de_calle(p, ana):
    b = dano(p, ana, "Bache")
    assert p.accion(ana, b["id"], "entregar", {})["paso"] == "entregado"
    assert p.accion(ana, b["id"], "atender", {})["paso"] == "atendido"


# --- servidor ---
BUZON_WEB = []


def alta_web(url, correo="a@ejemplo.test"):
    return http(f"{url}/api/registro", {"nombre": "Ana", "correo": correo, "clave": CLAVE, "acepta_aviso": True})


def cuenta_web(url):
    cookie = alta_web(url)[2]["Set-Cookie"].split(";")[0]
    assert http(f"{url}/api/confirmar", {"codigo": codigo(BUZON_WEB)}, cookie)[0] == 200
    return cookie
@pytest.fixture
def url(tmp_path):
    s = app.crear_servidor(tmp_path, puerto=0)
    BUZON_WEB.clear()
    s.plataforma.enviar = lambda para, asunto, texto: BUZON_WEB.append((para, texto))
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
    c, _, h = alta_web(url)
    galleta = h["Set-Cookie"]
    assert c == 200 and "HttpOnly" in galleta and "SameSite=Strict" in galleta
    cookie = galleta.split(";")[0]
    assert http(f"{url}/api/danos", cookie=cookie)[0] == 403
    assert http(f"{url}/api/confirmar", {"codigo": codigo(BUZON_WEB)}, cookie)[0] == 200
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
    cookie = cuenta_web(url)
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
    ana = persona(con_buzon(p))
    d = dano(p, ana)
    assert list(s3.objetos) == [("img", f"sivia/{d['foto']}")]
    assert p.leer_archivo(d["foto"])[:2] == b"\xff\xd8"
    assert not list(tmp_path.rglob("*.jpg"))


def test_publicada_la_cookie_es_segura_y_solo_acepta_su_dominio(tmp_path, monkeypatch):
    for k, v in {"SIVIA_DOMINIOS": "sivia.ejemplo.test", "SIVIA_RESPONSABLE": "Ejemplo",
                 "SIVIA_CONTACTO": "datos@ejemplo.test", "SMTP_HOST": "smtp.ejemplo.test"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(correo, "mandar", lambda *a: None)
    s = app.crear_servidor(tmp_path, puerto=0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{s.server_address[1]}"

        def pide(host):
            req = urllib.request.Request(f"{base}/api/registro", data=json.dumps(
                {"nombre": "Ana", "correo": f"{len(host)}@ejemplo.test", "clave": CLAVE, "acepta_aviso": True}).encode(),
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


# --- correo, contraseña, límites y aviso ---
def test_sin_confirmar_el_correo_no_se_usa_la_cuenta(p):
    u = p.registrar("Ana", "ana@ejemplo.test", CLAVE, acepta_aviso=True)
    assert p.buzon[-1][0] == "ana@ejemplo.test"
    with pytest.raises(Error) as e:
        dano(p, u)
    assert e.value.codigo == 403
    with pytest.raises(Error):
        p.confirmar(u, "000000" if codigo(p.buzon) != "000000" else "111111")
    assert dano(p, p.confirmar(u, codigo(p.buzon)))["paso"] == "guardado"


def test_cinco_codigos_malos_anulan_el_bueno(p):
    u = p.registrar("Ana", "ana@ejemplo.test", CLAVE, acepta_aviso=True)
    bueno = codigo(p.buzon)
    for _ in range(5):
        with pytest.raises(Error):
            p.confirmar(u, "xxxxxx")
    with pytest.raises(Error):
        p.confirmar(u, bueno)
    p.reenviar(u)
    assert p.confirmar(u, codigo(p.buzon))["correo_ok"]


def test_recuperar_cambia_la_clave_cierra_sesiones_y_el_codigo_sirve_una_vez(p, ana):
    vieja = p.abrir_sesion(ana)
    p.recuperar("ANA@ejemplo.test")
    c = codigo(p.buzon)
    p.restablecer("ana@ejemplo.test", c, "otra-clave-nueva")
    assert p.de_sesion(vieja) is None
    assert p.entrar("ana@ejemplo.test", "otra-clave-nueva")["id"] == ana["id"]
    with pytest.raises(Error):
        p.entrar("ana@ejemplo.test", CLAVE)
    with pytest.raises(Error):
        p.restablecer("ana@ejemplo.test", c, "tercera-clave-larga")


def test_recuperar_no_revela_si_el_correo_existe(p, ana):
    antes = len(p.buzon)
    assert p.recuperar("nadie@ejemplo.test") is None and len(p.buzon) == antes
    with pytest.raises(Error) as e:
        p.restablecer("nadie@ejemplo.test", "123456", "otra-clave-nueva")
    with pytest.raises(Error) as f:
        p.restablecer("ana@ejemplo.test", "123456", "otra-clave-nueva")
    assert str(e.value) == str(f.value)


def test_el_codigo_vence(p, ana, monkeypatch):
    p.recuperar("ana@ejemplo.test")
    ahora = datos.time.time()
    monkeypatch.setattr(datos.time, "time", lambda: ahora + 31 * 60)
    with pytest.raises(Error):
        p.restablecer("ana@ejemplo.test", codigo(p.buzon), "otra-clave-nueva")


def test_no_hay_cuenta_sin_aceptar_el_aviso(p):
    with pytest.raises(Error):
        p.registrar("Ana", "ana@ejemplo.test", CLAVE)
    with pytest.raises(Error):
        p.alta_constructora("Obras", "Jalisco", "Zapopan", "3300000000", "D", "d@ejemplo.test", CLAVE)
    assert not p._q("SELECT * FROM usuarios") and not p._q("SELECT * FROM empresas")


def test_limite_por_ventana_de_tiempo(p, monkeypatch):
    for _ in range(3):
        p.limitar("x", 3, 60)
    with pytest.raises(Error) as e:
        p.limitar("x", 3, 60)
    assert e.value.codigo == 429
    ahora = datos.time.time()
    monkeypatch.setattr(datos.time, "time", lambda: ahora + 61)
    p.limitar("x", 3, 60)


def test_cada_cuenta_tiene_tope_de_fotos_al_dia(p, ana, monkeypatch):
    monkeypatch.setattr(datos, "SUBIDAS_AL_DIA", 2)
    dano(p, ana)
    dano(p, ana)
    with pytest.raises(Error) as e:
        dano(p, ana)
    assert e.value.codigo == 429


def test_una_base_anterior_se_actualiza_y_sus_cuentas_siguen_sirviendo(tmp_path):
    with sqlite3.connect(tmp_path / "sivia.db") as c:
        c.execute("CREATE TABLE usuarios(id INTEGER PRIMARY KEY, correo TEXT UNIQUE, sal TEXT, hash TEXT, "
                  "nombre TEXT, rol TEXT, empresa_id INTEGER, activo INTEGER DEFAULT 1)")
        c.execute("INSERT INTO usuarios VALUES(1,'v@ejemplo.test','00','x','V','particular',NULL,1)")
    c.close()
    assert datos.Plataforma(tmp_path).usuario(1)["correo_ok"] == 1


def test_http_tope_de_cuentas_nuevas_por_persona(url):
    codigos = [alta_web(url, f"{i}@ejemplo.test")[0] for i in range(6)]
    assert codigos == [200] * 5 + [429]


def test_http_sirve_los_modulos_de_la_pagina(url):
    for ruta in ("/app.js", "/orbita.js", "/guia.js", "/portada.js", "/muestras.js"):
        c, _, h = http(url + ruta)
        assert c == 200 and h["Content-Type"].startswith("text/javascript")


def test_publicada_exige_servidor_de_correo(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    with pytest.raises(SystemExit):
        correo.enviador(publicada=True)


def test_el_correo_se_envia_cifrado(monkeypatch):
    hechos = []

    class SMTPFalso:
        def __init__(self, *a, **k):
            hechos.append(("abre", a))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def starttls(self, context):
            hechos.append(("tls", context is not None))

        def login(self, u, c):
            hechos.append(("entra", u))

        def send_message(self, m):
            hechos.append(("manda", m["To"]))

    monkeypatch.setattr(correo.smtplib, "SMTP", SMTPFalso)
    for k, v in {"SMTP_HOST": "smtp.ejemplo.test", "SMTP_USER": "a@ejemplo.test", "SMTP_PASSWORD": "x"}.items():
        monkeypatch.setenv(k, v)
    correo.mandar("z@ejemplo.test", "Asunto", "Texto")
    assert [h[0] for h in hechos] == ["abre", "tls", "entra", "manda"]


def test_con_brevo_el_correo_sale_por_https(monkeypatch):
    pedidos = []

    class Respuesta:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    monkeypatch.setattr(correo.urllib.request, "urlopen", lambda req, timeout: pedidos.append(req) or Respuesta())
    monkeypatch.setenv("BREVO_API_KEY", "clave-de-ejemplo")
    monkeypatch.setenv("SMTP_DE", "a@ejemplo.test")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    assert correo.enviador(publicada=True)
    correo.mandar("z@ejemplo.test", "Asunto", "Texto")
    req = pedidos[0]
    assert req.full_url == "https://api.brevo.com/v3/smtp/email" and req.get_header("Api-key") == "clave-de-ejemplo"
    assert json.loads(req.data) == {"sender": {"email": "a@ejemplo.test", "name": "SIVIA"},
                                    "to": [{"email": "z@ejemplo.test"}], "subject": "Asunto", "textContent": "Texto"}


def test_en_render_el_limite_usa_la_direccion_del_visitante(tmp_path, monkeypatch):
    for k, v in {"RENDER": "true", "RENDER_EXTERNAL_HOSTNAME": "s.ejemplo.test", "SIVIA_RESPONSABLE": "E",
                 "SIVIA_CONTACTO": "d@ejemplo.test", "SMTP_HOST": "smtp.ejemplo.test"}.items():
        monkeypatch.setenv(k, v)
    m = app.Manejador.__new__(app.Manejador)
    m.client_address = ("10.0.0.1", 1)

    class Servidor:
        dominios = {"s.ejemplo.test"}

    m.server = Servidor()
    m.headers = {"CF-Connecting-IP": "203.0.113.5", "X-Forwarded-For": "1.1.1.1, 10.0.0.9"}
    con_cf = m._quien()
    m.headers = {"CF-Connecting-IP": "203.0.113.5", "X-Forwarded-For": "2.2.2.2, 10.0.0.8"}
    assert m._quien() == con_cf
    m.headers = {"CF-Connecting-IP": "203.0.113.6", "X-Forwarded-For": "2.2.2.2, 10.0.0.8"}
    assert m._quien() != con_cf


# --- administrador ---
def admin(p):
    persona(p, "Adm", "adm@ejemplo.test")
    return p.hacer_admin("ADM@ejemplo.test")


def test_solo_una_cuenta_confirmada_puede_ser_administradora(p):
    with pytest.raises(Error):
        p.hacer_admin("nadie@ejemplo.test")
    p.registrar("B", "b@ejemplo.test", CLAVE, acepta_aviso=True)
    with pytest.raises(Error):
        p.hacer_admin("b@ejemplo.test")
    assert admin(p)["rol"] == "admin"


def test_quien_ya_tiene_registros_o_empresa_no_se_convierte(p, ana):
    dano(p, ana)
    with pytest.raises(Error):
        p.hacer_admin("ana@ejemplo.test")
    d = constructora(p)
    with pytest.raises(Error):
        p.hacer_admin(d["correo"])


def test_el_administrador_aprueba_y_suspende_constructoras(p, ana):
    d = constructora(p, verificar=False)
    a = admin(p)
    [e] = p.empresas_admin(a)
    assert e["correo"] == "dueno1@ejemplo.test" and not e["verificada"]
    p.verificar_admin(a, e["id"], True)
    assert p.constructoras("Jalisco", "Zapopan")[0]["id"] == d["empresa_id"]
    p.verificar_admin(a, e["id"], False)
    assert p.constructoras("Jalisco", "Zapopan") == []
    assert any("Adm" == x["usuario"] for x in p.bitacora(p.usuario(d["id"])))
    with pytest.raises(Error):
        p.verificar_admin(a, 999, True)


def test_nadie_mas_administra_y_el_administrador_no_ve_lo_privado(p, ana):
    registro = dano(p, ana)
    d = constructora(p)
    a = admin(p)
    for otro in (ana, d, None):
        with pytest.raises(Error):
            p.empresas_admin(otro)
    with pytest.raises(Error):
        p.verificar_admin(d, d["empresa_id"], True)
    assert p.lista_danos(a) == [] and p.lista_planos(a) == []
    assert not p.puede_ver_archivo(a, registro["foto"])
    for prohibido in (lambda: dano(p, a), lambda: p.guardar_plano(a, {"nombre": "x", "imagen": foto()})):
        with pytest.raises(Error) as e:
            prohibido()
        assert e.value.codigo == 403


def test_http_panel_de_administrador(url):
    cookie = cuenta_web(url)
    assert http(f"{url}/api/admin/empresas", cookie=cookie)[0] == 403
    assert http(f"{url}/api/admin/empresas")[0] == 401


def test_el_motivo_del_correo_fallido_no_incluye_direcciones():
    import io
    import urllib.error
    import correo
    e = urllib.error.HTTPError("u", 401, "no", {}, io.BytesIO(b'{"message":"Key not found for ana@ejemplo.test"}'))
    motivo = correo._motivo(e)
    assert "401" in motivo and "Key not found" in motivo and "ana@" not in motivo


def test_cuadrilla_solo_ve_y_atiende_lo_asignado(p, ana):
    d = constructora(p)
    s = supervisor(p, d)
    c = p.agregar_personal(d, "Carla", "carla@ejemplo.test", CLAVE, "cuadrilla")
    obra = p.crear_obra(d, "Obra", "Zapopan")
    mio, otro = dano(p, s, obra_id=obra["id"]), dano(p, s, obra_id=obra["id"])
    assert p.lista_danos(c) == []
    p.buzon.clear()
    p.accion(s, mio["id"], "asignar", {"usuario_id": c["id"]})
    assert p.buzon[-1][0] == "carla@ejemplo.test"
    assert [x["id"] for x in p.lista_danos(c)] == [mio["id"]]
    assert p.puede_ver_archivo(c, mio["foto"]) and not p.puede_ver_archivo(c, otro["foto"])
    for accion, cuerpo in (("urgencia", {"urgencia": "espera"}), ("asignar", {"usuario_id": c["id"]}),
                           ("cerrar", {}), ("reabrir", {})):
        with pytest.raises(Error):
            p.accion(c, mio["id"], accion, cuerpo)
    for prohibido in (lambda: dano(p, c, obra_id=obra["id"]), lambda: p.lista_obras(c), lambda: p.equipo(c)):
        with pytest.raises(Error):
            prohibido()
    assert p.accion(c, mio["id"], "atender", {"foto": foto()})["paso"] == "atendido"
    with pytest.raises(Error):      # no se asigna a quien no es de la cuadrilla
        p.accion(s, otro["id"], "asignar", {"usuario_id": ana["id"]})


def test_la_cuadrilla_no_ve_telefono_ni_acepta_solicitudes(p, ana):
    d = constructora(p)
    c = p.agregar_personal(d, "Carla", "carla@ejemplo.test", CLAVE, "cuadrilla")
    r = pedir(p, ana, dano(p, ana), d)
    p.accion(d, r["id"], "aceptar", {})
    p.accion(d, r["id"], "cotizar", {"monto": 100, "dias": 2})
    p.buzon.clear()
    p.accion(ana, r["id"], "contratar", {})
    assert p.buzon[-1][0] == "dueno1@ejemplo.test"
    p.accion(d, r["id"], "asignar", {"usuario_id": c["id"]})
    visto = p.lista_danos(c)[0]
    assert visto["telefono"] is None and visto["monto"] is None and visto["donde"]
    p.buzon.clear()
    p.accion(c, r["id"], "atender", {"foto": foto()})
    assert p.buzon[-1][0] == "ana@ejemplo.test" and "Calle Falsa" not in p.buzon[-1][1]


def test_el_administrador_entra_con_codigo(p):
    a = admin(p)
    assert p.segundo_paso(a, None) is False
    with pytest.raises(Error):
        p.segundo_paso(a, "000000" if codigo(p.buzon) != "000000" else "111111")
    assert p.segundo_paso(a, codigo(p.buzon)) is True


def test_denuncias_y_bajas(p, ana):
    d = constructora(p)
    r = pedir(p, ana, dano(p, ana), d)
    a = admin(p)
    with pytest.raises(Error):
        p.denunciar(ana, r["id"], "x")
    p.denunciar(d, r["id"], "no es un daño")
    n = p.lista_denuncias(a)[0]
    assert p.puede_ver_archivo(a, n["foto"])
    p.resolver_denuncia(a, n["id"], True)
    assert p.lista_danos(ana) == [] and p.lista_denuncias(a) == []
    assert not p.puede_ver_archivo(a, n["foto"])
    p.activar_usuario(a, ana["id"], False)
    with pytest.raises(Error):
        p.entrar("ana@ejemplo.test", CLAVE)
    with pytest.raises(Error):
        p.activar_usuario(a, a["id"], False)
    with pytest.raises(Error):
        p.usuarios_admin(d)
    assert any("borró" in x["accion"] for x in p.bitacora_admin(a))


def test_cotizacion_visita_calificacion_y_garantia(p, ana):
    d = constructora(p)
    r = pedir(p, ana, dano(p, ana), d)
    p.accion(d, r["id"], "aceptar", {})
    with pytest.raises(Error):
        p.accion(d, r["id"], "visita", {"fecha": "2020-01-01T10:00"})
    p.accion(d, r["id"], "visita", {"fecha": "2099-01-01T10:00"})
    c = p.accion(d, r["id"], "cotizar", {"conceptos": [{"concepto": "Resane", "cantidad": "2", "precio": "150"}],
                                        "dias": 3, "garantia": 6, "monto": 1})
    assert c["monto"] == 300 and c["garantia"] == 6
    with pytest.raises(Error):
        p.accion(ana, r["id"], "calificar", {"estrellas": 5})
    p.accion(ana, r["id"], "contratar", {})
    listo = p.accion(d, r["id"], "atender", {"foto": foto()})
    assert listo["garantia_hasta"] > listo["atendido"]
    with pytest.raises(Error):
        p.accion(d, r["id"], "calificar", {"estrellas": 5})
    p.accion(ana, r["id"], "calificar", {"estrellas": 4, "resena": "Bien"})
    with pytest.raises(Error):
        p.accion(ana, r["id"], "calificar", {"estrellas": 1})
    e = p.constructoras("Jalisco", "Zapopan")[0]
    assert e["estrellas"] == 4 and e["resenas"] == ["Bien"]
    assert p.accion(ana, r["id"], "garantia", {"motivo": "volvió la grieta"})["paso"] == "contratado"


def test_pedir_demostracion_la_ve_solo_el_administrador(p, ana):
    a = admin(p)
    x = {"nombre": "Lu", "empresa": "Obras Lu", "telefono": "3312345678", "correo": "lu@ejemplo.test",
         "acepta_aviso": True}
    with pytest.raises(Error):
        p.pedir_demo({**x, "acepta_aviso": False})
    p.buzon.clear()
    p.pedir_demo(x)
    assert p.buzon and "3312345678" not in p.buzon[-1][1]
    with pytest.raises(Error):
        p.interesados(ana)
    i = p.interesados(a)[0]
    p.atender_interesado(a, i["id"], True)
    assert p.interesados(a)[0]["atendido"] == 1


# --- alta, perfil público, métricas y seguimiento ---
def test_el_rfc_y_los_trabajos_se_validan(p):
    alta = lambda n, **k: p.alta_constructora(f"E{n}", "Jalisco", "Zapopan", "3300000000", "D", f"e{n}@ejemplo.test",
                                              CLAVE, acepta_aviso=True, **k)
    for malo in ({"rfc": "123"}, {"especialidades": ["Magia"]}, {"especialidades": "Grietas y resanes"}):
        with pytest.raises(Error):
            alta(1, **malo)
    e = alta(1, rfc="abc-010203-xy1", especialidades=["Grietas y resanes"])["empresa"]
    assert e["rfc"] == "ABC010203XY1" and e["especialidades"] == "Grietas y resanes"


def test_el_rfc_solo_lo_ve_el_dueno_y_no_cambia_ya_aprobado(p):
    d = constructora(p)
    p.editar_empresa(d, "Zapopan", "3300000000", "ABC010203XY1", [])
    d = p.usuario(d["id"])
    p.editar_empresa(d, "Zapopan", "3300000000")            # sin tocarlo se conserva
    assert p.usuario(d["id"])["empresa"]["rfc"] == "ABC010203XY1"
    with pytest.raises(Error):
        p.editar_empresa(d, "Zapopan", "3300000000", "ZZZ010203XY1")
    assert "rfc" not in p.usuario(supervisor(p, d)["id"])["empresa"]
    assert "ABC010203XY1" not in json.dumps([p.perfil(d["empresa_id"]), p.constructoras("Jalisco", "Zapopan")])


def test_perfil_publico_solo_de_aprobadas_y_sus_fotos(p, ana):
    d = constructora(p, verificar=False)
    otro = constructora(p, 2)
    f = p.agregar_trabajo(d, "Losa", foto())[0]
    with pytest.raises(Error):
        p.perfil(d["empresa_id"])
    assert p.puede_ver_archivo(d, f["foto"])
    assert not any(p.puede_ver_archivo(u, f["foto"]) for u in (None, ana, otro))
    p.verificar(d["empresa_id"])
    assert p.puede_ver_archivo(None, f["foto"])
    perfil = p.perfil(d["empresa_id"])
    assert perfil["fotos"][0]["titulo"] == "Losa" and "telefono" not in perfil
    with pytest.raises(Error):
        p.quitar_trabajo(otro, f["id"])
    with pytest.raises(Error):
        p.agregar_trabajo(ana, "x", foto())
    assert p.quitar_trabajo(d, f["id"]) == [] and not p._q("SELECT * FROM archivos")
    with pytest.raises(FileNotFoundError):
        p.leer_archivo(f["foto"])


def test_tope_de_fotos_del_perfil(p):
    d = constructora(p)
    for i in range(datos.FOTOS_DE_TRABAJOS):
        p.agregar_trabajo(d, f"T{i}", foto())
    with pytest.raises(Error):
        p.agregar_trabajo(d, "de más", foto())


def test_el_administrador_pide_lo_que_falta_y_avisa(p, ana):
    d = constructora(p, verificar=False)
    a = admin(p)
    with pytest.raises(Error):
        p.observar(ana, d["empresa_id"], "x")
    p.buzon.clear()
    p.observar(a, d["empresa_id"], "Sube tu constancia")
    assert p.buzon[-1][0] == d["correo"] and p.usuario(d["id"])["empresa"]["observacion"] == "Sube tu constancia"
    p.verificar_admin(a, d["empresa_id"], True)
    assert "aprob" in p.buzon[-1][1] or "apareces" in p.buzon[-1][1]
    assert p.usuario(d["id"])["empresa"]["observacion"] is None
    with pytest.raises(Error):
        p.observar(a, d["empresa_id"], "ya no")


def test_se_avisa_al_administrador_cuando_hay_una_empresa_por_revisar(p):
    a = admin(p)
    p.buzon.clear()
    constructora(p, verificar=False)
    assert p.buzon[-1][0] == a["correo"]


def test_metricas_del_embudo_por_empresa(p, ana):
    d, otro = constructora(p), constructora(p, 2)
    uno, dos = pedir(p, ana, dano(p, ana), d), pedir(p, ana, dano(p, ana), d)
    p.accion(d, dos["id"], "rechazar", {"motivo": "lejos"})
    p.accion(d, uno["id"], "aceptar", {})
    p.accion(d, uno["id"], "cotizar", {"monto": 500, "dias": 2})
    p.accion(d, uno["id"], "cotizar", {"monto": 700, "dias": 2})       # corregir no cuenta dos veces
    p.accion(ana, uno["id"], "contratar", {})
    m = p.metricas(d)
    assert (m["recibidas"], m["cotizadas"], m["contratadas"], m["contratado_mes"]) == (2, 1, 1, 700)
    assert m["horas_respuesta"] is not None and p.metricas(otro)["recibidas"] == 0
    with pytest.raises(Error):
        p.metricas(ana)


def test_el_tiempo_de_respuesta_se_promedia_en_horas():
    e = lambda dano_id, paso, fecha: {"dano_id": dano_id, "empresa_id": 1, "paso": paso, "fecha": fecha}
    m = datos._embudo_solicitudes([e(1, "solicitado", "2026-12-01T10:00"), e(1, "aceptado", "2026-12-01T12:00"),
                                   e(2, "solicitado", "2026-12-01T10:00"), e(2, "rechazado", "2026-12-01T14:00"),
                                   e(3, "atendido", "2026-12-02T10:00")])
    assert m == {"recibidas": 2, "cotizadas": 0, "contratadas": 0, "atendidas": 0, "horas_respuesta": 3.0}


def test_negocio_es_solo_del_administrador_y_cuenta_sin_datos_personales(p, ana):
    a = admin(p)
    dano(p, ana)
    p.contar("foto")
    p.contar("foto")
    n = p.negocio(a)
    assert n["embudo"] == {"camara": 0, "foto": 2, "guardado": 1, "solicitado": 0}
    assert n["archivos"] == 1 and n["bytes"] > 0 and "ana@ejemplo.test" not in json.dumps(n)
    for u in (ana, constructora(p)):
        with pytest.raises(Error):
            p.negocio(u)


def test_el_enlace_de_seguimiento_no_revela_datos_y_se_apaga(p, ana):
    d = constructora(p)
    r = dano(p, ana, nota="el portón azul")
    clave = p.accion(ana, r["id"], "compartir", {})["seguimiento"]
    assert p.accion(ana, r["id"], "compartir", {})["seguimiento"] == clave
    pedir(p, ana, r, d)
    s = p.seguimiento(clave)
    texto = json.dumps(s, ensure_ascii=False)
    assert s["paso"] == "solicitado" and s["historial"][0]["paso"] == "solicitado"
    assert not any(x in texto for x in ("Calle Falsa", "3311112222", "portón", ".jpg", "Ana", "Obras 1"))
    assert "seguimiento" not in p.lista_danos(d)[0]
    with pytest.raises(Error):
        p.accion(d, r["id"], "compartir", {})
    p.accion(ana, r["id"], "descompartir", {})
    with pytest.raises(Error):
        p.seguimiento(clave)


def test_la_nota_se_oculta_hasta_aceptar(p, ana):
    d = constructora(p)
    r = pedir(p, ana, dano(p, ana, nota="el portón azul"), d)
    assert p.lista_danos(d)[0]["nota"] is None
    assert p.accion(d, r["id"], "aceptar", {})["nota"] == "el portón azul"


def test_mejor_calificadas_primero(p, ana):
    constructora(p, 1)
    d = constructora(p, 2)
    r = pedir(p, ana, dano(p, ana), d)
    p.accion(d, r["id"], "aceptar", {})
    p.accion(d, r["id"], "cotizar", {"monto": 5, "dias": 1})
    p.accion(ana, r["id"], "contratar", {})
    p.accion(d, r["id"], "atender", {"foto": foto()})
    p.accion(ana, r["id"], "calificar", {"estrellas": 5})
    assert [e["nombre"] for e in p.constructoras("Jalisco", "Zapopan")] == ["Obras 2", "Obras 1"]


def test_http_paginas_publicas_y_conteo(url):
    assert http(f"{url}/api/salud")[0] == 200
    assert http(f"{url}/api/seguimiento/{'x' * 22}")[0] == 404
    assert http(f"{url}/api/constructoras/99")[0] == 404
    assert http(f"{url}/api/paso", {"paso": "camara"})[0] == 200
    assert http(f"{url}/api/paso", {"paso": "guardado"})[0] == 400
    assert http(f"{url}/api/admin/negocio")[0] == 401
    cookie = cuenta_web(url)
    assert http(f"{url}/api/metricas", cookie=cookie)[0] == 403


def test_http_la_pagina_se_revalida_y_los_datos_no_se_guardan(url):
    _, _, h = http(f"{url}/app.js")
    pedido = urllib.request.Request(f"{url}/app.js", headers={"If-None-Match": f"W/{h['ETag']}"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(pedido)
    assert e.value.code == 304 and h["Cache-Control"] == "no-cache"
    assert http(f"{url}/api/yo")[2]["Cache-Control"] == "no-store"
    assert http(f"{url}/manifest.webmanifest")[2]["Content-Type"].startswith("application/manifest+json")


def test_lo_que_guarda_el_navegador_sin_conexion_existe_y_no_son_datos():
    sw = (app.AQUI / "web" / "sw.js").read_text(encoding="utf-8")
    rutas = re.findall(r'"(/[^"]*)"', re.search(r"PAGINA = \[(.*?)\]", sw).group(1))
    assert rutas and all(r in app.WEB for r in rutas)


# --- avisos, encuesta y atrasos ---
def terminado(p, ana, d):
    r = pedir(p, ana, dano(p, ana), d)
    p.accion(d, r["id"], "aceptar", {})
    p.accion(d, r["id"], "cotizar", {"monto": 5, "dias": 1})
    p.accion(ana, r["id"], "contratar", {})
    p.accion(d, r["id"], "atender", {"foto": foto()})
    return r


def test_avisos_dentro_de_la_app_sin_datos_del_cliente(p, ana):
    d = constructora(p)
    s = supervisor(p, d)
    p.buzon.clear()
    r = pedir(p, ana, dano(p, ana), d)
    assert [b[0] for b in p.buzon] == [d["correo"]]              # al supervisor no le llega correo
    for u in (d, s):
        a = p.avisos(u)
        assert a["nuevos"] == 1 and a["lista"][0]["dano_id"] == r["id"]
        assert "Calle Falsa" not in json.dumps(a) and "3311112222" not in json.dumps(a)
    assert p.avisos(ana) == {"nuevos": 0, "lista": []}
    visto = p.avisos(d)["lista"][0]["id"]
    pedir(p, ana, dano(p, ana), d)                               # llega otro mientras miraba
    p.avisos_vistos(d, visto)
    assert p.avisos(d)["nuevos"] == 1 and p.avisos(s)["nuevos"] == 2


def test_apagar_los_correos_no_apaga_los_avisos_ni_los_codigos(p, ana):
    d = constructora(p)
    assert p.preferencias(ana, False)["avisos_correo"] == 0
    r = pedir(p, ana, dano(p, ana), d)
    p.buzon.clear()
    p.accion(d, r["id"], "aceptar", {})
    assert p.buzon == [] and p.avisos(ana)["nuevos"] == 1
    p.recuperar(ana["correo"])
    assert p.buzon[-1][0] == ana["correo"]


def test_encuesta_una_vez_y_solo_tras_un_trabajo_terminado(p, ana):
    d, a = constructora(p), admin(p)
    s = supervisor(p, d)
    with pytest.raises(Error):
        p.opinar(ana, 10, "")
    terminado(p, ana, d)
    assert p.opinion_pendiente(d)["pendiente"] and not p.opinion_pendiente(s)["pendiente"]
    for malo in (11, -1, "9", True, None):
        with pytest.raises(Error):
            p.opinar(ana, malo, "")
    p.opinar(ana, 10, "Muy claro")
    p.opinar(d, 3, "")
    with pytest.raises(Error):
        p.opinar(ana, 0, "")
    n = p.negocio(a)
    assert n["clientes"] == {"respuestas": 1, "nps": 100} and n["duenos"] == {"respuestas": 1, "nps": -100}
    assert n["activas"] == 1 and [c["comentario"] for c in n["comentarios"]] == ["Muy claro"]
    assert "ana@ejemplo.test" not in json.dumps(n)


def test_solicitud_atrasada_despues_de_un_dia(p, ana):
    d = constructora(p)
    r = pedir(p, ana, dano(p, ana), d)
    assert p.metricas(d)["atrasadas"] == []
    p._q("UPDATE eventos SET fecha='2026-01-01T10:00' WHERE dano_id=?", r["id"])
    assert p.metricas(d)["atrasadas"] == [r["id"]]
    p.accion(d, r["id"], "aceptar", {})
    assert p.metricas(d)["atrasadas"] == []


def test_borrar_un_registro_denunciado_borra_sus_avisos(p, ana):
    d, a = constructora(p), admin(p)
    r = pedir(p, ana, dano(p, ana), d)
    p.denunciar(d, r["id"], "no es un daño")
    p.resolver_denuncia(a, p.lista_denuncias(a)[0]["id"], True)
    assert p.avisos(d)["lista"] == []


def test_http_avisos_y_preferencias(url):
    assert http(f"{url}/api/avisos")[0] == 401
    cookie = cuenta_web(url)
    assert json.loads(http(f"{url}/api/avisos", cookie=cookie)[1])["nuevos"] == 0
    assert http(f"{url}/api/avisos", {"hasta": "x"}, cookie)[0] == 400
    assert json.loads(http(f"{url}/api/preferencias", {"avisos_correo": False}, cookie)[1])["avisos_correo"] == 0
    assert http(f"{url}/api/opinion", {"puntos": 9}, cookie)[0] == 409
