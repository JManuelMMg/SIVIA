"""
Servidor de SIVIA.

En tu PC:      python app.py                      (base y bucket de .env; sin .env, SQLite y disco)
               python app.py --datos datos_demo   (todo local, ignora .env)
Publicado:     SIVIA_ESCUCHA=0.0.0.0  SIVIA_DOMINIOS=tu.dominio  (detrás de un proxy con HTTPS),
               más SMTP_* (correo), SIVIA_RESPONSABLE y SIVIA_CONTACTO (aviso de privacidad)
"""
import argparse
import base64
import hashlib
import json
import os
import re
import sqlite3
import sys
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import almacen
import correo
import datos

AQUI = Path(__file__).resolve().parent
sys.path.append(str(AQUI.parent / "plataforma"))   # en el repositorio publicado, inferencia.py está junto
import inferencia  # noqa: E402  (detector de calle v9; sus dependencias se cargan al usarlo)

CLASE_A_DANO = {"alcantarilla_riesgo": "Coladera sin tapa", "alcantarilla_tapada": "Coladera tapada",
                "arbol_riesgo": "Árbol o poste por caer", "dano_pavimento": "Bache"}
WEB = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
       "/orbita.js": ("orbita.js", "text/javascript"), "/guia.js": ("guia.js", "text/javascript"), "/portada.js": ("portada.js", "text/javascript"), "/estilo.css": ("estilo.css", "text/css"),
       "/muestras.js": ("muestras.js", "text/javascript"), "/medidor.js": ("medidor.js", "text/javascript"), "/sw.js": ("sw.js", "text/javascript"),
       "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
       "/icono-192.png": ("icono-192.png", "image/png"), "/icono-512.png": ("icono-512.png", "image/png"),
       "/logo.png": ("logo.png", "image/png"), "/icono.png": ("icono.png", "image/png")}
CSP = ("default-src 'self'; script-src 'self' https://unpkg.com; worker-src 'self' blob: https://unpkg.com; "
       "connect-src 'self' https://unpkg.com; img-src 'self' data: blob:; media-src 'self' blob:; "
       "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
MAXIMO = 15 * 1024 * 1024
LOCALES = ("127.0.0.1", "localhost")


def dominios():
    """Nombres con los que se publicó el sitio; vacío = solo esta PC."""
    lista = os.environ.get("SIVIA_DOMINIOS", "") + "," + os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
    return {d.strip().lower() for d in lista.split(",") if d.strip()}


def modelo_de_calle():
    """El ONNX puede estar en plataforma/modelo (despliegue) o en entrenamiento/modelo (esta PC)."""
    if not inferencia.MODELO.exists():
        local = AQUI.parent / "entrenamiento" / "modelo" / inferencia.MODELO.name
        if local.exists():
            inferencia.MODELO = local
    if not inferencia.disponible():
        return False
    if not inferencia.cargado():
        inferencia._det = inferencia.Detector(inferencia.MODELO)   # el valor por defecto quedó fijado al importar
    return True


def analizar(b64):
    """Sugerencias del detector de calle. No guarda la foto. Para concreto todavía no hay modelo."""
    if not modelo_de_calle():
        return {"disponible": False, "hallazgos": []}
    try:
        _, dets, _, _ = inferencia.analizar(base64.b64decode(b64 or "", validate=True), espera_s=20)
    except inferencia.ErrorInferencia as e:
        raise datos.Error(str(e), e.codigo)
    return {"disponible": True, "hallazgos": [
        {"dano": CLASE_A_DANO[d["clase"]], "confianza": d["confianza"], "caja": d["caja"]} for d in dets]}


class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _enviar(self, codigo, cuerpo, tipo="application/json", cookie=None, etiqueta=None):
        if not isinstance(cuerpo, bytes):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", f"{tipo}; charset=utf-8" if "image" not in tipo else tipo)
        if codigo != 304:
            self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
        if self._host() not in LOCALES:
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        # la página se vuelve a pedir solo si cambió; datos y fotos nunca se guardan en el navegador
        self.send_header("Cache-Control", "no-cache" if etiqueta else "no-store")
        if etiqueta:
            self.send_header("ETag", etiqueta)
        if cookie is not None:
            edad = 8 * 3600 if cookie else 0
            segura = "" if self._host() in LOCALES else "; Secure"
            self.send_header("Set-Cookie",
                             f"sesion={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age={edad}{segura}")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _host(self):
        return self.headers.get("Host", "").split(":")[0].lower()

    def _quien(self):
        """Huella de la dirección de quien llama, para los límites (no se guarda la IP)."""
        ip = self.client_address[0]
        if self.server.dominios:   # detrás del proxy: la dirección la agrega él al final de la lista
            saltos = [s.strip() for s in self.headers.get("X-Forwarded-For", "").split(",") if s.strip()]
            n = int(os.environ.get("SIVIA_PROXIES", "1"))
            if len(saltos) >= n:
                ip = saltos[-n]
            # Render pone Cloudflare delante: él escribe esta cabecera y el visitante no puede falsearla
            if os.environ.get("RENDER"):
                ip = self.headers.get("CF-Connecting-IP") or ip
        return hashlib.sha256(ip.encode()).hexdigest()[:24]

    def _ficha(self):
        try:
            c = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return ""
        return c["sesion"].value if "sesion" in c else ""

    def do_GET(self):
        self._atender(self._leer)

    def do_POST(self):
        self._atender(self._escribir)

    def _atender(self, funcion):
        if self._host() not in LOCALES and self._host() not in self.server.dominios:
            return self._enviar(403, {"error": "dominio no permitido"})
        url = urlsplit(self.path)
        try:
            funcion(url.path, {k: v[0] for k, v in parse_qs(url.query).items()})
        except datos.Error as e:
            self._enviar(e.codigo, {"error": str(e)})
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError, sqlite3.Error):
            self._enviar(400, {"error": "Solicitud mal formada."})
        except Exception as e:  # base o bucket caídos: avisar sin filtrar detalles
            if type(e).__module__.startswith("psycopg") and type(e).__name__ in ("DataError", "IntegrityError",
                    "InvalidTextRepresentation", "NumericValueOutOfRange", "UniqueViolation", "CharacterNotInRepertoire"):
                return self._enviar(400, {"error": "Solicitud mal formada."})
            print(f"Error {type(e).__name__} en {url.path}", file=sys.stderr)
            self._enviar(503, {"error": "El servicio no está disponible. Intenta en un momento."})

    def _leer(self, ruta, q):
        p = self.server.plataforma
        if ruta in WEB:
            nombre, tipo = WEB[ruta]
            cuerpo = (AQUI / "web" / nombre).read_bytes()
            etiqueta = f'"{hashlib.sha256(cuerpo).hexdigest()[:20]}"'
            if etiqueta in self.headers.get("If-None-Match", ""):     # el proxy puede anteponer W/
                return self._enviar(304, b"", tipo, etiqueta=etiqueta)
            return self._enviar(200, cuerpo, tipo, etiqueta=etiqueta)
        if ruta == "/api/salud":       # para un vigilante de disponibilidad
            p._uno("SELECT 1 AS n")
            return self._enviar(200, {"ok": True})
        if m := re.fullmatch(r"/api/seguimiento/([\w-]{20,40})", ruta):
            return self._enviar(200, p.seguimiento(m.group(1)))
        if m := re.fullmatch(r"/api/constructoras/(\d{1,9})", ruta):
            return self._enviar(200, p.perfil(int(m.group(1))))
        u = p.de_sesion(self._ficha())
        archivo = re.fullmatch(r"/archivos/([0-9a-f]{32}\.jpg)", ruta)
        if archivo and p.puede_ver_archivo(u, archivo.group(1)):
            return self._enviar(200, p.leer_archivo(archivo.group(1)), "image/jpeg")
        if ruta == "/api/yo":
            return self._enviar(200, {"usuario": u, "estados": datos.ESTADOS, "danos": datos.DANOS, "aviso": aviso(),
                                      "especialidades": datos.ESPECIALIDADES})
        if ruta == "/api/constructoras":
            return self._enviar(200, p.constructoras(q.get("estado", ""), q.get("municipio", "")))
        if ruta == "/api/repetidos":
            n = p.repetidos(u, q.get("dano"), q.get("estado"), q.get("municipio", ""))
            return self._enviar(200, {"personas": n})
        listas = {"/api/avisos": p.avisos, "/api/opinion": p.opinion_pendiente, "/api/metricas": p.metricas, "/api/trabajos": p.trabajos, "/api/admin/negocio": p.negocio,
                  "/api/danos": p.lista_danos, "/api/planos": p.lista_planos, "/api/obras": p.lista_obras,
                  "/api/equipo": p.equipo, "/api/bitacora": p.bitacora, "/api/admin/empresas": p.empresas_admin,
                  "/api/cuadrilla": p.cuadrilla, "/api/admin/usuarios": p.usuarios_admin,
                  "/api/admin/denuncias": p.lista_denuncias, "/api/admin/interesados": p.interesados, "/api/admin/bitacora": p.bitacora_admin}
        if ruta in listas:
            return self._enviar(200, listas[ruta](u))
        self._enviar(404, {"error": "No existe."})

    def _escribir(self, ruta, _q):
        # otro sitio no puede mandar application/json sin permiso: corta los envíos cruzados
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._enviar(415, {"error": "Se esperaba JSON."})
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= MAXIMO:
            return self._enviar(413, {"error": "El archivo pesa demasiado."})
        x = json.loads(self.rfile.read(n))
        p = self.server.plataforma
        if ruta in ("/api/entrar", "/api/registro", "/api/alta-constructora"):
            if ruta == "/api/entrar":
                u = p.entrar(x.get("correo"), x.get("clave"))
                if not p.segundo_paso(u, x.get("codigo")):
                    return self._enviar(200, {"doble": True})
            else:
                p.limitar(f"alta:{self._quien()}", 5, 86400)
                if ruta == "/api/registro":
                    u = p.registrar(x.get("nombre"), x.get("correo"), x.get("clave"), x.get("acepta_aviso"))
                else:
                    u = p.alta_constructora(*(x.get(k) for k in ("empresa", "estado", "municipios", "telefono",
                                                                 "nombre", "correo", "clave", "acepta_aviso", "rfc",
                                                                 "especialidades")))
            p.cerrar_sesion(self._ficha())
            return self._enviar(200, u, cookie=p.abrir_sesion(u))
        if ruta == "/api/salir":
            p.cerrar_sesion(self._ficha())
            return self._enviar(200, {}, cookie="")
        if ruta == "/api/detectar":
            p.limitar(f"foto:{self._quien()}", 60, 3600)
            return self._enviar(200, analizar(x.get("foto")))
        if ruta in ("/api/recuperar", "/api/restablecer"):
            p.limitar(f"clave:{self._quien()}", 10, 3600)
            if ruta == "/api/recuperar":
                p.recuperar(x.get("correo"))
            else:
                p.restablecer(x.get("correo"), x.get("codigo"), x.get("clave"))
            return self._enviar(200, {})
        if ruta == "/api/demo":
            p.limitar(f"demo:{self._quien()}", 3, 86400)
            p.pedir_demo(x)
            return self._enviar(200, {})
        if ruta == "/api/paso":        # cuántas veces se abre la cámara y se toma foto; sin decir quién
            if x.get("paso") not in ("camara", "foto"):
                raise datos.Error("Paso desconocido.")
            p.limitar(f"paso:{self._quien()}", 60, 3600)
            p.contar(x["paso"])
            return self._enviar(200, {})
        u = p.de_sesion(self._ficha())
        if not u:
            raise datos.Error("Entra a tu cuenta.", 401)
        if ruta == "/api/confirmar":
            return self._enviar(200, p.confirmar(u, x.get("codigo")))
        if ruta == "/api/reenviar":
            p.reenviar(u)
            return self._enviar(200, {})
        if m := re.fullmatch(r"/api/danos/(\d+)/denunciar", ruta):
            p.denunciar(u, int(m.group(1)), x.get("motivo"))
            return self._enviar(200, {})
        if m := re.fullmatch(r"/api/admin/interesados/(\d+)", ruta):
            p.atender_interesado(u, int(m.group(1)), x.get("atendido"))
            return self._enviar(200, {})
        if m := re.fullmatch(r"/api/admin/usuarios/(\d+)", ruta):
            p.activar_usuario(u, int(m.group(1)), x.get("activo"))
            return self._enviar(200, {})
        if m := re.fullmatch(r"/api/admin/denuncias/(\d+)", ruta):
            p.resolver_denuncia(u, int(m.group(1)), x.get("borrar") is True)
            return self._enviar(200, {})
        if m := re.fullmatch(r"/api/danos/(\d+)/([a-z]+)", ruta):
            return self._enviar(200, p.accion(u, int(m.group(1)), m.group(2), x))
        if m := re.fullmatch(r"/api/planos/(\d+)", ruta):
            return self._enviar(200, p.marcar_plano(u, int(m.group(1)), x.get("marcas")))
        if m := re.fullmatch(r"/api/equipo/(\d+)", ruta):
            p.activar_personal(u, int(m.group(1)), x.get("activo"))
            return self._enviar(200, {})
        if m := re.fullmatch(r"/api/admin/empresas/(\d+)", ruta):
            if "observacion" in x:
                p.observar(u, int(m.group(1)), x["observacion"])
            else:
                p.verificar_admin(u, int(m.group(1)), x.get("verificada"))
            return self._enviar(200, {})
        if ruta == "/api/danos":
            return self._enviar(200, p.guardar_dano(u, x))
        if ruta == "/api/testigo":
            return self._enviar(200, {"personas": p.sumar_testigo(u, x.get("dano"), x.get("estado"),
                                                                  x.get("municipio", ""))})
        if ruta == "/api/planos":
            return self._enviar(200, p.guardar_plano(u, x))
        if ruta == "/api/obras":
            return self._enviar(200, p.crear_obra(u, x.get("nombre"), x.get("municipio")))
        if ruta == "/api/equipo":
            return self._enviar(200, p.agregar_personal(u, x.get("nombre"), x.get("correo"), x.get("clave"),
                                                           x.get("rol") or "supervisor"))
        if ruta == "/api/avisos":
            p.avisos_vistos(u, x.get("hasta"))
            return self._enviar(200, {})
        if ruta == "/api/preferencias":
            return self._enviar(200, p.preferencias(u, x.get("avisos_correo")))
        if ruta == "/api/opinion":
            p.opinar(u, x.get("puntos"), x.get("comentario"))
            return self._enviar(200, {})
        if ruta == "/api/trabajos":
            return self._enviar(200, p.agregar_trabajo(u, x.get("titulo"), x.get("foto")))
        if m := re.fullmatch(r"/api/trabajos/(\d+)/quitar", ruta):
            return self._enviar(200, p.quitar_trabajo(u, int(m.group(1))))
        if ruta == "/api/empresa":
            p.editar_empresa(u, x.get("municipios"), x.get("telefono"), x.get("rfc"), x.get("especialidades"))
            return self._enviar(200, {})
        self._enviar(404, {"error": "No existe."})


def aviso():
    """Quién responde por los datos personales (aparece en el aviso de privacidad)."""
    return {k: os.environ.get(f"SIVIA_{k.upper()}", "") for k in ("responsable", "domicilio", "contacto")}


def crear_servidor(carpeta, puerto=8140, url_bd=None, fotos=None):
    s = ThreadingHTTPServer((os.environ.get("SIVIA_ESCUCHA", "127.0.0.1"), puerto), Manejador)
    s.dominios = dominios()
    publicada = bool(s.dominios) or s.server_address[0] != "127.0.0.1"
    if publicada and not (aviso()["responsable"] and aviso()["contacto"]):
        raise SystemExit("Para publicar SIVIA define SIVIA_RESPONSABLE y SIVIA_CONTACTO (aviso de privacidad).")
    s.plataforma = datos.Plataforma(carpeta, url_bd, fotos)
    s.plataforma.enviar = correo.enviador(publicada)
    return s


def configuracion(carpeta):
    """Con --datos todo es local; sin él, la base y el bucket de .env o del entorno."""
    if carpeta:
        return carpeta, None, None
    almacen.cargar_env()
    return str(AQUI / "datos_locales"), os.environ.get("DATABASE_URL"), almacen.del_entorno()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8140)))
    ap.add_argument("--datos", help="carpeta local; ignora la base y el bucket de .env")
    a = ap.parse_args()
    carpeta, url_bd, fotos = configuracion(a.datos)
    servidor = crear_servidor(carpeta, a.port, url_bd, fotos)
    print(f"SIVIA en http://127.0.0.1:{servidor.server_address[1]} "
          f"(base: {'PostgreSQL' if url_bd else 'SQLite'}; fotos: {'bucket' if fotos else 'disco'})")
    servidor.serve_forever()
