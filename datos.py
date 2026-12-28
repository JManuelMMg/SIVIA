"""
Datos y reglas de SIVIA: cuentas, roles, daños, solicitudes, obras y planos (PostgreSQL o SQLite).
Toda la autorización vive aquí; el servidor solo traduce HTTP.
"""
import base64
import hashlib
import hmac
import io
import json
import secrets
import threading
import time
from datetime import date, datetime
from pathlib import Path

from PIL import Image, ImageOps

import almacen as fotos
import bd

ESTADOS = ("Aguascalientes", "Baja California", "Baja California Sur", "Campeche", "Chiapas", "Chihuahua",
           "Ciudad de México", "Coahuila", "Colima", "Durango", "Estado de México", "Guanajuato", "Guerrero",
           "Hidalgo", "Jalisco", "Michoacán", "Morelos", "Nayarit", "Nuevo León", "Oaxaca", "Puebla", "Querétaro",
           "Quintana Roo", "San Luis Potosí", "Sinaloa", "Sonora", "Tabasco", "Tamaulipas", "Tlaxcala",
           "Veracruz", "Yucatán", "Zacatecas")
# tipo: (urgencia sugerida, categoría, consejo)
DANOS = {
    "Se ve el fierro": ("urgente", "edif", "Aléjate de la zona y pide revisión hoy."),
    "Se cayó un pedazo": ("urgente", "edif", "No pases por debajo y pide revisión hoy."),
    "Grieta": ("pronto", "edif", "Toma otra foto en una semana para ver si creció."),
    "Óxido": ("pronto", "edif", "Busca humedad y pide una revisión."),
    "Manchas blancas": ("espera", "edif", "Revisa si hay alguna fuga o filtración."),
    "Coladera sin tapa": ("urgente", "vial", "No te acerques y avisa hoy."),
    "Árbol o poste por caer": ("urgente", "vial", "Aléjate y llama al 911."),
    "Bache": ("pronto", "vial", "Rodéalo con cuidado y repórtalo."),
    "Banqueta rota": ("pronto", "vial", "Cuidado al pasar; repórtala."),
    "Coladera tapada": ("pronto", "vial", "Con lluvia puede inundar: repórtala."),
    "Grieta en pavimento": ("espera", "vial", "Repórtala antes de que se vuelva bache."),
}
URGENCIAS = ("urgente", "pronto", "espera")
EMPRESA = ("supervisor", "dueno")          # deciden; la cuadrilla solo atiende lo que le asignan
PERSONAL = ("cuadrilla", "supervisor")     # a quién invita y da de baja el dueño
CON_CONTACTO = ("aceptado", "cotizado", "contratado", "atendido", "cerrado")
MARCAS = ("circulo", "flecha", "punto", "lapiz")
SUBIDAS_AL_DIA = 50          # fotos y planos por cuenta
MINUTOS_CODIGO = 30
ASUNTOS = {"confirmar": "Confirma tu correo en SIVIA", "recuperar": "Cambia tu contraseña de SIVIA",
           "entrar": "Tu código para entrar a SIVIA"}
CODIGO_MALO = "El código no es válido o ya venció. Pide uno nuevo."


class Error(Exception):
    def __init__(self, mensaje, codigo=400):
        super().__init__(mensaje)
        self.codigo = codigo


def _texto(valor, nombre, maximo=120):
    t = str(valor or "").strip()[:maximo]
    if not t:
        raise Error(f"Falta {nombre}.")
    return t


def _telefono(valor):
    t = "".join(c for c in str(valor or "") if c.isdigit())
    if not 10 <= len(t) <= 13:
        raise Error("Escribe un teléfono de 10 dígitos.")
    return t


def _numero(valor, nombre, maximo):
    try:
        n = float(valor)
    except (TypeError, ValueError):
        raise Error(f"Falta {nombre}.")
    if not 0 < n <= maximo:
        raise Error(f"Revisa {nombre}.")
    return n


def _norma(t):
    return " ".join(str(t).lower().split())


def _hash(clave, sal):
    return hashlib.pbkdf2_hmac("sha256", clave.encode(), sal, 310_000).hex()


def _token(t):
    return hashlib.sha256(t.encode()).hexdigest()


TABLAS = """
    CREATE TABLE IF NOT EXISTS empresas(id {id}, nombre TEXT, estado TEXT, municipios TEXT,
      telefono TEXT, verificada INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS usuarios(id {id}, correo TEXT UNIQUE, sal TEXT, hash TEXT,
      nombre TEXT, rol TEXT, empresa_id INTEGER, activo INTEGER DEFAULT 1, correo_ok INTEGER DEFAULT 1,
  acepto_aviso TEXT);
    CREATE TABLE IF NOT EXISTS sesiones(token TEXT PRIMARY KEY, usuario_id INTEGER, vence DOUBLE PRECISION);
    CREATE TABLE IF NOT EXISTS obras(id {id}, empresa_id INTEGER, nombre TEXT, municipio TEXT);
    CREATE TABLE IF NOT EXISTS danos(id {id}, creado TEXT, autor_id INTEGER,
      empresa_id INTEGER, obra_id INTEGER, dano TEXT, donde TEXT, estado TEXT, municipio TEXT, urgencia TEXT,
      foto TEXT, foto_despues TEXT, paso TEXT, constructora_id INTEGER, telefono TEXT, monto DOUBLE PRECISION,
      dias DOUBLE PRECISION, motivo TEXT, plano_id INTEGER, asignado_id INTEGER, conceptos TEXT, garantia INTEGER, visita TEXT,
      atendido TEXT, calificacion INTEGER, resena TEXT);
    CREATE TABLE IF NOT EXISTS interesados(id {id}, fecha TEXT, nombre TEXT, empresa TEXT, telefono TEXT,
      correo TEXT, mensaje TEXT, atendido INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS denuncias(id {id}, fecha TEXT, dano_id INTEGER, usuario_id INTEGER,
      motivo TEXT, resuelta TEXT);
    CREATE TABLE IF NOT EXISTS medidas(id {id}, dano_id INTEGER, fecha TEXT, mm DOUBLE PRECISION);
    CREATE TABLE IF NOT EXISTS testigos(dano_id INTEGER, usuario_id INTEGER, UNIQUE(dano_id, usuario_id));
    CREATE TABLE IF NOT EXISTS planos(id {id}, autor_id INTEGER, empresa_id INTEGER,
      nombre TEXT, archivo TEXT, marcas TEXT DEFAULT '[]');
    CREATE TABLE IF NOT EXISTS bitacora(id {id}, fecha TEXT, empresa_id INTEGER,
      usuario TEXT, accion TEXT);
CREATE TABLE IF NOT EXISTS codigos(usuario_id INTEGER, uso TEXT, hash TEXT, vence DOUBLE PRECISION,
  intentos INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS limites(clave TEXT, momento DOUBLE PRECISION);
"""


class Plataforma:
    def __init__(self, carpeta, url_bd=None, almacen=None, esquema=None):
        self.almacen = almacen or fotos.Disco(Path(carpeta) / "archivos")
        if url_bd:
            self.bd = bd.Postgres(url_bd, esquema)
        else:
            Path(carpeta).mkdir(parents=True, exist_ok=True)
            self.bd = bd.SQLite(Path(carpeta) / "sivia.db")
        self.fallos = {}
        self.candado = threading.Lock()
        self.enviar = lambda para, asunto, texto: None   # el servidor pone aquí el envío de correo
        for sentencia in TABLAS.split(";"):
            if sentencia.strip():
                self._q(sentencia.strip().replace("{id}", self.bd.identidad))
        # bases creadas antes: se agregan las columnas; sus cuentas quedan como confirmadas
        for tabla, columna in (("usuarios", "correo_ok INTEGER DEFAULT 1"), ("usuarios", "acepto_aviso TEXT"),
                               ("danos", "asignado_id INTEGER"), ("danos", "conceptos TEXT"),
                               ("danos", "garantia INTEGER"), ("danos", "visita TEXT"), ("danos", "atendido TEXT"),
                               ("danos", "calificacion INTEGER"), ("danos", "resena TEXT")):
            try:
                self._q(f"SELECT {columna.split()[0]} FROM {tabla} LIMIT 1")
            except Exception:
                self._q(f"ALTER TABLE {tabla} ADD COLUMN {columna}")

    def borrar_esquema_de_pruebas(self):
        self.bd.borrar_esquema()

    def _q(self, sql, *v):
        return self.bd.consulta(sql, v)

    def _uno(self, sql, *v):
        filas = self._q(sql, *v)
        return filas[0] if filas else None

    def _nuevo(self, tabla, **campos):
        fila = self._uno(f"INSERT INTO {tabla}({','.join(campos)}) VALUES({','.join('?' * len(campos))}) RETURNING *",
                         *campos.values())
        return fila.get("id")

    def _cambia(self, tabla, rid, **campos):
        self._q(f"UPDATE {tabla} SET {','.join(k + '=?' for k in campos)} WHERE id=?", *campos.values(), rid)

    def _anota(self, empresa_id, u, accion):
        if empresa_id:
            self._nuevo("bitacora", fecha=datetime.now().isoformat(timespec="minutes"), empresa_id=empresa_id,
                        usuario=u["nombre"], accion=accion)

    @staticmethod
    def _sesion_requerida(u, *roles):
        if not u:
            raise Error("Entra a tu cuenta.", 401)
        if roles and u["rol"] not in roles:
            raise Error("Tu cuenta no puede hacer eso.", 403)
        if not u.get("correo_ok"):
            raise Error("Confirma tu correo para continuar.", 403)

    def limitar(self, clave, maximo, segundos):
        """Como mucho `maximo` veces cada `segundos`. Vive en la base: reiniciar no lo borra."""
        with self.candado:
            ahora = time.time()
            self._q("DELETE FROM limites WHERE clave=? AND momento<?", clave, ahora - segundos)
            if self._uno("SELECT COUNT(*) AS n FROM limites WHERE clave=?", clave)["n"] >= maximo:
                raise Error("Llegaste al límite. Intenta más tarde.", 429)
            self._q("INSERT INTO limites VALUES(?,?)", clave, ahora)

    # ---------- cuentas ----------
    def usuario(self, uid):
        u = self._uno("SELECT id,correo,nombre,rol,empresa_id,activo,correo_ok FROM usuarios WHERE id=?", uid)
        if u and u["empresa_id"]:
            u["empresa"] = self._uno("SELECT * FROM empresas WHERE id=?", u["empresa_id"])
        return u

    @staticmethod
    def _valida_clave(clave):
        if len(str(clave or "")) < 10 or len(str(clave)) > 200:
            raise Error("La contraseña debe tener al menos 10 caracteres.")
        return str(clave)

    def _valida_cuenta(self, nombre, correo, clave):
        nombre, correo = _texto(nombre, "tu nombre", 80), _texto(correo, "el correo", 120).lower()
        if "@" not in correo or any(c.isspace() or c in ",;<>" for c in correo):
            raise Error("Revisa el correo.")
        self._valida_clave(clave)
        if self._uno("SELECT 1 FROM usuarios WHERE correo=?", correo):
            raise Error("Ya hay una cuenta con ese correo.")
        return nombre, correo

    def _crear_usuario(self, nombre, correo, clave, rol, empresa_id=None, confirmado=False):
        sal = secrets.token_bytes(16)
        ahora = datetime.now().isoformat(timespec="minutes")
        u = self.usuario(self._nuevo("usuarios", correo=correo, sal=sal.hex(), hash=_hash(str(clave), sal),
                                     nombre=nombre, rol=rol, empresa_id=empresa_id, correo_ok=int(confirmado),
                                     acepto_aviso=None if confirmado else ahora))
        if not confirmado:
            self._manda_codigo(u, "confirmar")
        return u

    @staticmethod
    def _exige_aviso(acepta):
        if acepta is not True:
            raise Error("Para crear la cuenta acepta el aviso de privacidad.")

    def registrar(self, nombre, correo, clave, acepta_aviso=False):
        self._exige_aviso(acepta_aviso)
        nombre, correo = self._valida_cuenta(nombre, correo, clave)
        return self._crear_usuario(nombre, correo, clave, "particular")

    # ---------- códigos por correo ----------
    def _manda_codigo(self, u, uso):
        self.limitar(f"codigo:{uso}:{u['id']}", 3, 3600)
        codigo = f"{secrets.randbelow(10**6):06d}"
        self._q("DELETE FROM codigos WHERE usuario_id=? AND uso=?", u["id"], uso)
        self._nuevo("codigos", usuario_id=u["id"], uso=uso, hash=_token(f"{u['id']}:{codigo}"),
                    vence=time.time() + MINUTOS_CODIGO * 60)
        self.enviar(u["correo"], ASUNTOS[uso], f"Tu código es {codigo}. Vence en {MINUTOS_CODIGO} minutos.\n"
                    "Si no lo pediste, ignora este mensaje.")

    def _usa_codigo(self, uid, uso, codigo):
        # el intento se cuenta en la misma orden que lee: cinco y el código deja de servir
        f = self._uno("UPDATE codigos SET intentos=intentos+1 WHERE usuario_id=? AND uso=? AND intentos<5 "
                      "AND vence>? RETURNING hash", uid, uso, time.time())
        if not f or not hmac.compare_digest(f["hash"], _token(f"{uid}:{str(codigo).strip()}")):
            raise Error(CODIGO_MALO)
        self._q("DELETE FROM codigos WHERE usuario_id=? AND uso=?", uid, uso)

    def confirmar(self, u, codigo):
        if not u:
            raise Error("Entra a tu cuenta.", 401)
        self._usa_codigo(u["id"], "confirmar", codigo)
        self._cambia("usuarios", u["id"], correo_ok=1)
        return self.usuario(u["id"])

    def reenviar(self, u):
        if not u:
            raise Error("Entra a tu cuenta.", 401)
        if not u["correo_ok"]:
            self._manda_codigo(u, "confirmar")

    def recuperar(self, correo):
        """No dice si la cuenta existe: siempre responde igual."""
        u = self._uno("SELECT id,correo,activo FROM usuarios WHERE correo=?", str(correo or "").strip().lower())
        if u and u["activo"]:
            try:
                self._manda_codigo(u, "recuperar")
            except Error as e:
                if e.codigo != 429:
                    raise

    def restablecer(self, correo, codigo, clave):
        clave = self._valida_clave(clave)
        correo = str(correo or "").strip().lower()
        u = self._uno("SELECT id,activo FROM usuarios WHERE correo=?", correo)
        if not (u and u["activo"]):
            raise Error(CODIGO_MALO)
        self._usa_codigo(u["id"], "recuperar", codigo)
        sal = secrets.token_bytes(16)
        self._cambia("usuarios", u["id"], sal=sal.hex(), hash=_hash(clave, sal), correo_ok=1)
        self._q("DELETE FROM sesiones WHERE usuario_id=?", u["id"])
        self.fallos.pop(correo, None)

    def alta_constructora(self, empresa, estado, municipios, telefono, nombre, correo, clave, acepta_aviso=False):
        self._exige_aviso(acepta_aviso)
        empresa = _texto(empresa, "el nombre de la empresa")
        if estado not in ESTADOS:
            raise Error("Elige un estado.")
        municipios, telefono = _texto(municipios, "los municipios donde trabajas", 500), _telefono(telefono)
        nombre, correo = self._valida_cuenta(nombre, correo, clave)
        eid = self._nuevo("empresas", nombre=empresa, estado=estado, municipios=municipios, telefono=telefono)
        return self._crear_usuario(nombre, correo, clave, "dueno", eid)

    def verificar(self, empresa_id, valor=True):
        """Solo lo llama el equipo de SIVIA desde verificar.py."""
        self._cambia("empresas", empresa_id, verificada=int(valor))

    def entrar(self, correo, clave):
        correo = str(correo or "").strip().lower()
        n, desde = self.fallos.get(correo, (0, 0))
        if n >= 5 and time.time() - desde < 900:
            raise Error("Demasiados intentos. Espera 15 minutos.", 429)
        u = self._uno("SELECT * FROM usuarios WHERE correo=?", correo)
        sal = bytes.fromhex(u["sal"]) if u else b"x" * 16
        ok = hmac.compare_digest(_hash(str(clave or "")[:200], sal), u["hash"] if u else "")
        if not (ok and u["activo"]):
            self.fallos[correo] = (n + 1 if time.time() - desde < 900 else 1, time.time())
            raise Error("Correo o contraseña incorrectos.", 401)
        self.fallos.pop(correo, None)
        return self.usuario(u["id"])

    def segundo_paso(self, u, codigo):
        """Doble paso del administrador: además de la contraseña, un código que llega a su correo."""
        if u["rol"] != "admin":
            return True
        if not codigo:
            self._manda_codigo(u, "entrar")
            return False
        self._usa_codigo(u["id"], "entrar", codigo)
        return True

    def abrir_sesion(self, u):
        t = secrets.token_urlsafe(32)
        self._nuevo("sesiones", token=_token(t), usuario_id=u["id"], vence=time.time() + 8 * 3600)
        return t

    def cerrar_sesion(self, t):
        self._q("DELETE FROM sesiones WHERE token=?", _token(t or ""))

    def de_sesion(self, t):
        s = self._uno("SELECT usuario_id FROM sesiones WHERE token=? AND vence>?", _token(t or ""), time.time())
        u = self.usuario(s["usuario_id"]) if s else None
        return u if u and u["activo"] else None

    # ---------- archivos ----------
    def _imagen(self, b64):
        try:
            crudo = base64.b64decode(b64 or "", validate=True)
            with Image.open(io.BytesIO(crudo)) as im:
                if im.width * im.height > 40_000_000:
                    raise Error("La imagen es demasiado grande.")
                limpia = ImageOps.exif_transpose(im).convert("RGB")
        except Error:
            raise
        except Exception:
            raise Error("Falta la foto, o no pude leerla. Usa JPG o PNG.")
        nombre = f"{secrets.token_hex(16)}.jpg"
        limpia.thumbnail((2400, 2400))
        limpia.info.pop("exif", None)
        salida = io.BytesIO()
        limpia.save(salida, "JPEG", quality=88, exif=b"")
        self.almacen.guardar(nombre, salida.getvalue())
        return nombre

    def leer_archivo(self, nombre):
        return self.almacen.leer(nombre)

    def puede_ver_archivo(self, u, nombre):
        if not u:
            return False
        if u["rol"] == "admin":      # solo la foto de algo denunciado y sin resolver, y queda anotado
            visto = any(nombre == n["foto"] for n in self.lista_denuncias(u))
            if visto:
                self._anota_admin(u, "abrió la foto de una denuncia")
            return visto
        return any(nombre in (d["foto"], d["foto_despues"]) for d in self._visibles(u)) or \
            any(p["archivo"] == nombre for p in self.lista_planos(u))

    # ---------- daños ----------
    def _visibles(self, u):
        if u["rol"] == "admin":
            return []          # administra empresas; no ve los registros de nadie
        if u["rol"] == "particular":
            return self._q("SELECT * FROM danos WHERE autor_id=?", u["id"])
        if u["rol"] == "cuadrilla":
            return self._q("SELECT * FROM danos WHERE asignado_id=? AND (empresa_id=? OR constructora_id=?)",
                           u["id"], u["empresa_id"], u["empresa_id"])
        return self._q("SELECT * FROM danos WHERE empresa_id=? OR constructora_id=?", u["empresa_id"], u["empresa_id"])

    def _presenta(self, u, d):
        return self._presenta_varios(u, [d])[0]

    def _presenta_varios(self, u, filas):
        """Tres consultas para toda la lista (no tres por registro: la base está lejos)."""
        if not filas:
            return []
        ids = [d["id"] for d in filas]
        marcas = ",".join("?" * len(ids))
        medidas, testigos = {}, {}
        for m in self._q(f"SELECT dano_id,fecha,mm FROM medidas WHERE dano_id IN ({marcas}) ORDER BY id", *ids):
            medidas.setdefault(m.pop("dano_id"), []).append(m)
        for t in self._q(f"SELECT dano_id, COUNT(*) AS n FROM testigos WHERE dano_id IN ({marcas}) GROUP BY dano_id", *ids):
            testigos[t["dano_id"]] = t["n"]
        nombres = {}
        empresas = sorted({d["constructora_id"] for d in filas if d["constructora_id"]})
        if empresas:
            marcas = ",".join("?" * len(empresas))
            nombres = {e["id"]: e for e in
                       self._q(f"SELECT id,nombre,telefono FROM empresas WHERE id IN ({marcas})", *empresas)}
        asignados = {}
        ids_personal = sorted({d["asignado_id"] for d in filas if d["asignado_id"]})
        if ids_personal and u["rol"] != "particular":
            marcas = ",".join("?" * len(ids_personal))
            asignados = {p["id"]: p["nombre"] for p in
                         self._q(f"SELECT id,nombre FROM usuarios WHERE id IN ({marcas})", *ids_personal)}
        salida = []
        for d in filas:
            d = dict(d)
            _, cat, consejo = DANOS[d["dano"]]
            d.update(categoria=cat, consejo=consejo, folio=f"SIVIA-{d['id']:05d}",
                     medidas=medidas.get(d["id"], []), testigos=1 + testigos.get(d["id"], 0))
            if d["constructora_id"]:
                d["constructora"] = nombres[d["constructora_id"]]["nombre"]
                d["constructora_tel"] = nombres[d["constructora_id"]]["telefono"]
            d["conceptos"] = json.loads(d["conceptos"] or "[]")
            d["garantia_hasta"] = self._fin_garantia(d)
            if u["rol"] in EMPRESA and not d["empresa_id"] and d["paso"] not in CON_CONTACTO:
                d["donde"] = d["telefono"] = None          # hasta aceptar, sin dirección ni teléfono
            if u["rol"] == "cuadrilla":
                d["telefono"] = d["monto"] = d["dias"] = None   # va al lugar; no habla de dinero
                d["conceptos"] = []
            if u["rol"] == "particular":
                d.pop("asignado_id")
            else:
                d["asignado"] = asignados.get(d["asignado_id"])
            d.pop("autor_id")
            salida.append(d)
        return salida

    @staticmethod
    def _fin_garantia(d):
        """Último día de la garantía: meses contados desde que se marcó atendido."""
        if not (d.get("garantia") and d.get("atendido")):
            return None
        ini = date.fromisoformat(d["atendido"])
        m = ini.month - 1 + d["garantia"]
        return date(ini.year + m // 12, m % 12 + 1, min(ini.day, 28)).isoformat()

    def lista_danos(self, u):
        self._sesion_requerida(u)
        orden = sorted(self._visibles(u), key=lambda d: (URGENCIAS.index(d["urgencia"]), -d["id"]))
        return self._presenta_varios(u, orden)

    def guardar_dano(self, u, x):
        self._sesion_requerida(u, "particular", *EMPRESA)
        tipo = x.get("dano")
        if tipo not in DANOS:
            raise Error("Elige qué ves.")
        obra = None
        if u["rol"] in EMPRESA:
            obra = self._uno("SELECT * FROM obras WHERE id=? AND empresa_id=?", x.get("obra_id"), u["empresa_id"])
            if not obra:
                raise Error("Elige una de tus obras.", 404)
        estado = x.get("estado") if not obra else u["empresa"]["estado"]
        if estado not in ESTADOS:
            raise Error("Elige un estado.")
        municipio = obra["municipio"] if obra else _texto(x.get("municipio"), "el municipio", 80)
        donde = _texto(x.get("donde"), "dónde está", 200)
        self.limitar(f"subida:{u['id']}", SUBIDAS_AL_DIA, 86400)
        rid = self._nuevo("danos", creado=datetime.now().isoformat(timespec="minutes"), autor_id=u["id"],
                          empresa_id=u["empresa_id"], obra_id=obra and obra["id"], dano=tipo, donde=donde,
                          estado=estado, municipio=municipio, urgencia=DANOS[tipo][0],
                          foto=self._imagen(x.get("foto")), paso="guardado")
        self._anota(u["empresa_id"], u, f"guardó daño {rid} en obra")
        return self._presenta(u, self._uno("SELECT * FROM danos WHERE id=?", rid))

    @staticmethod
    def _conceptos(lista):
        if not lista:
            return []
        if not isinstance(lista, list) or len(lista) > 30:
            raise Error("Revisa los conceptos.")
        return [{"concepto": _texto(i.get("concepto") if isinstance(i, dict) else "", "el concepto", 120),
                 "cantidad": _numero(i.get("cantidad"), "la cantidad", 1e6),
                 "precio": _numero(i.get("precio"), "el precio", 1e8)} for i in lista]

    def _busca_dano(self, u, rid):
        d = next((d for d in self._visibles(u) if d["id"] == rid), None)
        if not d:
            raise Error("No existe ese registro.", 404)
        return d

    def accion(self, u, rid, nombre, x):
        """Único lugar donde cambia un daño: quién puede, desde qué paso y con qué datos."""
        self._sesion_requerida(u)
        d = self._busca_dano(u, rid)
        particular, paso = u["rol"] == "particular", d["paso"]
        gestor, cuadrilla = u["rol"] in EMPRESA, u["rol"] == "cuadrilla"
        obra = bool(d["empresa_id"])
        vial = DANOS[d["dano"]][1] == "vial"

        def exige(quien, *pasos):
            if not quien:
                raise Error("Tu cuenta no puede hacer eso.", 403)
            if pasos and paso not in pasos:
                raise Error(f"No se puede: el registro está en «{paso}».", 409)

        c = {}
        if nombre == "medida":
            exige(particular or obra)          # la cuadrilla solo llega a lo asignado
            if d["dano"] != "Grieta":
                raise Error("Las medidas son para grietas.")
            self._nuevo("medidas", dano_id=rid, fecha=datetime.now().date().isoformat(),
                        mm=_numero(x.get("mm"), "la medida", 500))
        elif nombre == "pedir":
            exige(particular, "guardado")
            if vial:
                raise Error("La calle pública la repara el municipio: imprime tu hoja y entrégala.")
            e = self._uno("SELECT * FROM empresas WHERE id=? AND verificada=1", x.get("empresa_id"))
            if not e:
                raise Error("Elige una constructora verificada.")
            if x.get("acepto") is not True:
                raise Error("Acepta compartir tus datos para enviar la solicitud.")
            plano = x.get("plano_id")
            if plano and not self._uno("SELECT 1 FROM planos WHERE id=? AND autor_id=?", plano, u["id"]):
                raise Error("Ese plano no es tuyo.", 404)
            c = dict(paso="solicitado", constructora_id=e["id"], telefono=_telefono(x.get("telefono")),
                     plano_id=plano or None, motivo=None)
        elif nombre == "aceptar":
            exige(gestor and not obra, "solicitado")
            c = dict(paso="aceptado")
        elif nombre == "rechazar":
            exige(gestor and not obra, "solicitado", "aceptado", "cotizado")
            c = dict(paso="guardado", motivo=_texto(x.get("motivo"), "el motivo", 200), constructora_id=None,
                     telefono=None, monto=None, dias=None, plano_id=None,
                     asignado_id=None, conceptos=None, garantia=None, visita=None)
        elif nombre == "urgencia":
            exige(gestor)
            if x.get("urgencia") not in URGENCIAS:
                raise Error("Elige la urgencia.")
            c = dict(urgencia=x["urgencia"])
        elif nombre == "cotizar":
            exige(gestor and not obra, "aceptado", "cotizado")
            conceptos = self._conceptos(x.get("conceptos"))
            monto = round(sum(i["cantidad"] * i["precio"] for i in conceptos), 2) if conceptos else x.get("monto")
            try:
                garantia = int(x.get("garantia") or 0)
            except (TypeError, ValueError):
                garantia = -1
            if not 0 <= garantia <= 120:
                raise Error("Revisa los meses de garantía.")
            c = dict(paso="cotizado", monto=_numero(monto, "el monto", 1e8), dias=_numero(x.get("dias"), "los días", 3650),
                     conceptos=json.dumps(conceptos, ensure_ascii=False), garantia=garantia)
        elif nombre == "visita":
            exige(gestor and not obra, "aceptado", "cotizado", "contratado")
            try:
                cuando = datetime.fromisoformat(str(x.get("fecha")))
            except ValueError:
                raise Error("Elige el día y la hora de la visita.")
            if cuando.date() < date.today():
                raise Error("La visita no puede ser en el pasado.")
            c = dict(visita=cuando.isoformat(timespec="minutes"))
        elif nombre == "calificar":
            exige(particular and d["constructora_id"], "atendido", "cerrado")
            if d["calificacion"]:
                raise Error("Ya calificaste este trabajo.", 409)
            if x.get("estrellas") not in (1, 2, 3, 4, 5):
                raise Error("Elige de 1 a 5 estrellas.")
            c = dict(calificacion=x["estrellas"], resena=str(x.get("resena") or "").strip()[:300])
        elif nombre == "garantia":
            exige(particular and d["constructora_id"], "atendido", "cerrado")
            fin = self._fin_garantia(d)
            if not fin or date.today().isoformat() > fin:
                raise Error("Este trabajo no tiene garantía vigente.", 409)
            c = dict(paso="contratado", motivo="Garantía: " + _texto(x.get("motivo"), "qué falló", 180))
        elif nombre == "contratar":
            exige(particular, "cotizado")
            c = dict(paso="contratado")
        elif nombre == "entregar":
            exige(particular and vial, "guardado")
            c = dict(paso="entregado")
        elif nombre == "asignar":
            exige(gestor, *(("guardado",) if obra else ("contratado",)))
            quien = x.get("usuario_id")
            if quien and not self._uno("SELECT 1 FROM usuarios WHERE id=? AND empresa_id=? AND rol='cuadrilla' "
                                       "AND activo=1", quien, u["empresa_id"]):
                raise Error("Elige a alguien de tu cuadrilla.", 404)
            c = dict(asignado_id=quien or None)
        elif nombre == "atender":
            if particular:
                # solo lo que nadie más está atendiendo
                exige(not d["constructora_id"], "guardado", "entregado")
            else:
                exige(True, *(("guardado",) if obra else ("contratado",)))
            c = dict(paso="atendido", atendido=date.today().isoformat())
            if not particular:
                c["foto_despues"] = self._imagen(x.get("foto"))
        elif nombre == "cerrar":
            exige(gestor or (particular and not d["constructora_id"]), "atendido")
            c = dict(paso="cerrado")
        elif nombre == "reabrir":
            exige(gestor or (particular and not d["constructora_id"]), "atendido", "cerrado")
            c = dict(paso="guardado" if not d["constructora_id"] else "contratado")
        else:
            raise Error("Acción desconocida.", 404)
        if c:
            self._cambia("danos", rid, **c)
        self._anota(u["empresa_id"], u, f"{nombre} en daño {rid}")
        nuevo = self._uno("SELECT * FROM danos WHERE id=?", rid)
        self._avisa(u, nombre, d, nuevo)
        if nombre == "rechazar":
            return {"id": rid, "paso": "rechazado"}
        return self._presenta(u, nuevo)

    # ---------- avisos por correo ----------
    def _avisa(self, u, accion, antes, d):
        """Aviso del cambio a quien le toca. Sin direcciones, teléfonos ni fotos: solo el folio."""
        folio = f"SIVIA-{d['id']:05d}"
        al_cliente = {"aceptar": "La constructora aceptó tu solicitud", "cotizar": "Ya tienes una cotización",
                      "rechazar": "La constructora no puede atender tu solicitud",
                      "atender": "Marcaron tu daño como atendido", "visita": "Agendaron una visita"}
        al_dueno = {"pedir": "Te llegó una solicitud de revisión", "contratar": "Aceptaron tu cotización",
                    "garantia": "Un cliente pidió aplicar la garantía"}
        if accion == "asignar":
            ids, texto = [d["asignado_id"]], "Te asignaron un trabajo"
        elif accion in al_dueno:
            ids = [f["id"] for f in self._q("SELECT id FROM usuarios WHERE empresa_id=? AND rol='dueno'",
                                            d["constructora_id"])]
            texto = al_dueno[accion]
        elif accion in al_cliente and not antes["empresa_id"] and u["id"] != antes["autor_id"]:
            ids, texto = [antes["autor_id"]], al_cliente[accion]
        else:
            return
        for uid in filter(None, ids):
            destino = self._uno("SELECT correo FROM usuarios WHERE id=? AND activo=1", uid)
            if destino:
                self.enviar(destino["correo"], f"SIVIA {folio}: {texto.lower()}",
                            f"{texto} (folio {folio}). Entra a SIVIA para ver el detalle.")

    # ---------- denuncias ----------
    def denunciar(self, u, rid, motivo):
        self._sesion_requerida(u, *EMPRESA)
        self._busca_dano(u, rid)
        self.limitar(f"denuncia:{u['id']}", 10, 86400)
        if not self._uno("SELECT 1 FROM denuncias WHERE dano_id=? AND resuelta IS NULL", rid):
            self._nuevo("denuncias", fecha=datetime.now().isoformat(timespec="minutes"), dano_id=rid,
                        usuario_id=u["id"], motivo=_texto(motivo, "el motivo", 200))
        self._anota(u["empresa_id"], u, f"denunció el daño {rid}")

    def lista_denuncias(self, u):
        self._sesion_requerida(u, "admin")
        return self._q("SELECT n.id, n.fecha, n.motivo, n.dano_id, d.dano, d.foto, d.municipio, d.estado, "
                       "q.nombre AS denuncia FROM denuncias n JOIN danos d ON d.id=n.dano_id "
                       "JOIN usuarios q ON q.id=n.usuario_id WHERE n.resuelta IS NULL ORDER BY n.id")

    def resolver_denuncia(self, u, nid, borrar):
        self._sesion_requerida(u, "admin")
        n = self._uno("SELECT * FROM denuncias WHERE id=? AND resuelta IS NULL", nid)
        if not n:
            raise Error("Esa denuncia ya se atendió.", 404)
        if borrar:
            d = self._uno("SELECT foto,foto_despues FROM danos WHERE id=?", n["dano_id"])
            for tabla, campo in (("medidas", "dano_id"), ("testigos", "dano_id"), ("danos", "id")):
                self._q(f"DELETE FROM {tabla} WHERE {campo}=?", n["dano_id"])
            for nombre in filter(None, (d["foto"], d["foto_despues"])):
                self.almacen.borrar(nombre)
        self._cambia("denuncias", nid, resuelta="borrado" if borrar else "descartada")
        self._anota_admin(u, f"denuncia {nid}: {'borró el daño' if borrar else 'descartó'} {n['dano_id']}")

    # ---------- calle ----------
    def _mismo(self, u, tipo, estado, municipio):
        self._sesion_requerida(u, "particular")
        if tipo not in DANOS or DANOS[tipo][1] != "vial":
            return []
        filas = self._q("SELECT * FROM danos WHERE dano=? AND estado=? AND empresa_id IS NULL AND autor_id!=? "
                        "AND paso NOT IN ('atendido','cerrado')", tipo, estado, u["id"])
        return [d for d in filas if _norma(d["municipio"]) == _norma(municipio)]

    def repetidos(self, u, tipo, estado, municipio):
        """Cuántas personas reportaron lo mismo en el municipio. No revela quién ni dónde."""
        d = self._mismo(u, tipo, estado, municipio)
        return self._presenta(u, d[0])["testigos"] if d else 0

    def sumar_testigo(self, u, tipo, estado, municipio):
        d = self._mismo(u, tipo, estado, municipio)
        if not d:
            raise Error("No encontré ese reporte.", 404)
        self._q("INSERT INTO testigos VALUES(?,?) ON CONFLICT DO NOTHING", d[0]["id"], u["id"])
        return self._presenta(u, d[0])["testigos"]

    # ---------- constructoras ----------
    def constructoras(self, estado, municipio):
        salida = []
        for e in self._q("SELECT * FROM empresas WHERE verificada=1 AND estado=? ORDER BY nombre", estado):
            if _norma(municipio) in [_norma(m) for m in e["municipios"].split(",")]:
                n = self._uno("SELECT COUNT(*) n FROM danos WHERE constructora_id=? AND paso='cerrado'", e["id"])["n"]
                r = self._q("SELECT calificacion,resena FROM danos WHERE constructora_id=? AND calificacion IS NOT NULL "
                            "ORDER BY id DESC", e["id"])
                salida.append({"id": e["id"], "nombre": e["nombre"], "trabajos": n, "opiniones": len(r),
                               "estrellas": round(sum(f["calificacion"] for f in r) / len(r), 1) if r else None,
                               "resenas": [f["resena"] for f in r if f["resena"]][:2]})
        return salida

    def crear_obra(self, u, nombre, municipio):
        self._sesion_requerida(u, *EMPRESA)
        rid = self._nuevo("obras", empresa_id=u["empresa_id"], nombre=_texto(nombre, "el nombre de la obra"),
                          municipio=_texto(municipio, "el municipio", 80))
        self._anota(u["empresa_id"], u, f"creó obra {rid}")
        return self._uno("SELECT * FROM obras WHERE id=?", rid)

    def lista_obras(self, u):
        self._sesion_requerida(u, *EMPRESA)
        return self._q("SELECT o.*, (SELECT COUNT(*) FROM danos d WHERE d.obra_id=o.id) total, "
                       "(SELECT COUNT(*) FROM danos d WHERE d.obra_id=o.id AND d.paso IN ('atendido','cerrado')) "
                       "atendidos FROM obras o WHERE empresa_id=? ORDER BY id DESC", u["empresa_id"])

    def equipo(self, u):
        self._sesion_requerida(u, "dueno")
        return self._q("SELECT id,nombre,correo,rol,activo FROM usuarios WHERE empresa_id=? ORDER BY id",
                       u["empresa_id"])

    def cuadrilla(self, u):
        self._sesion_requerida(u, *EMPRESA)
        return self._q("SELECT id,nombre FROM usuarios WHERE empresa_id=? AND rol='cuadrilla' AND activo=1 "
                       "ORDER BY nombre", u["empresa_id"])

    def agregar_personal(self, u, nombre, correo, clave, rol="supervisor"):
        self._sesion_requerida(u, "dueno")
        if rol not in PERSONAL:
            raise Error("Elige si es cuadrilla o supervisor.")
        nombre, correo = self._valida_cuenta(nombre, correo, clave)
        nuevo = self._crear_usuario(nombre, correo, clave, rol, u["empresa_id"], confirmado=True)
        self._anota(u["empresa_id"], u, f"dio de alta a {nombre}")
        return nuevo

    def activar_personal(self, u, uid, activo):
        self._sesion_requerida(u, "dueno")
        otro = self._uno("SELECT * FROM usuarios WHERE id=? AND empresa_id=? AND rol IN ('cuadrilla','supervisor')", uid,
                         u["empresa_id"])
        if not otro:
            raise Error("No existe esa persona en tu equipo.", 404)
        self._cambia("usuarios", uid, activo=int(bool(activo)))
        self._q("DELETE FROM sesiones WHERE usuario_id=?", uid)
        self._anota(u["empresa_id"], u, f"{'reactivó' if activo else 'dio de baja'} a {otro['nombre']}")

    def editar_empresa(self, u, municipios, telefono):
        self._sesion_requerida(u, "dueno")
        self._cambia("empresas", u["empresa_id"], municipios=_texto(municipios, "los municipios", 500),
                     telefono=_telefono(telefono))
        self._anota(u["empresa_id"], u, "cambió los datos de la empresa")

    def bitacora(self, u):
        self._sesion_requerida(u, "dueno")
        return self._q("SELECT fecha,usuario,accion FROM bitacora WHERE empresa_id=? ORDER BY id DESC LIMIT 100",
                       u["empresa_id"])

    # ---------- administrador de SIVIA ----------
    def hacer_admin(self, correo):
        """Solo desde admin.py (quien tiene la base). La cuenta no debe tener nada suyo que quedaría oculto."""
        u = self._uno("SELECT id,rol,correo_ok,empresa_id FROM usuarios WHERE correo=?", str(correo).strip().lower())
        if not u:
            raise Error("No hay cuenta con ese correo: créala primero en la página.", 404)
        if not u["correo_ok"]:
            raise Error("Esa cuenta aún no confirma su correo.")
        ocupada = u["empresa_id"] or self._uno("SELECT 1 FROM danos WHERE autor_id=?", u["id"]) \
            or self._uno("SELECT 1 FROM planos WHERE autor_id=?", u["id"])
        if ocupada:
            raise Error("Esa cuenta ya tiene empresa, registros o planos. Usa otra cuenta para administrar.")
        self._cambia("usuarios", u["id"], rol="admin")
        return self.usuario(u["id"])

    def empresas_admin(self, u):
        self._sesion_requerida(u, "admin")
        return self._q("SELECT e.*, u.correo, u.nombre AS dueno FROM empresas e JOIN usuarios u "
                       "ON u.empresa_id=e.id AND u.rol='dueno' ORDER BY e.verificada, e.id DESC")

    def verificar_admin(self, u, empresa_id, valor):
        self._sesion_requerida(u, "admin")
        if not self._uno("SELECT 1 FROM empresas WHERE id=?", empresa_id):
            raise Error("No existe esa empresa.", 404)
        self.verificar(empresa_id, bool(valor))
        self._anota(empresa_id, u, "aprobó la empresa" if valor else "suspendió la empresa")

    def _anota_admin(self, u, accion):
        self._nuevo("bitacora", fecha=datetime.now().isoformat(timespec="minutes"), empresa_id=None,
                    usuario=u["nombre"], accion=accion)

    def usuarios_admin(self, u):
        self._sesion_requerida(u, "admin")
        return self._q("SELECT id,nombre,correo,rol,activo FROM usuarios ORDER BY id DESC LIMIT 500")

    def activar_usuario(self, u, uid, activo):
        self._sesion_requerida(u, "admin")
        otro = self._uno("SELECT nombre,rol FROM usuarios WHERE id=?", uid)
        if not otro:
            raise Error("No existe esa cuenta.", 404)
        if otro["rol"] == "admin":
            raise Error("A un administrador no se le da de baja desde aquí.", 403)
        self._cambia("usuarios", uid, activo=int(bool(activo)))
        self._q("DELETE FROM sesiones WHERE usuario_id=?", uid)
        self._anota_admin(u, f"{'reactivó' if activo else 'dio de baja'} la cuenta {uid}")

    def bitacora_admin(self, u):
        self._sesion_requerida(u, "admin")
        return self._q("SELECT b.fecha,b.usuario,b.accion,e.nombre AS empresa FROM bitacora b "
                       "LEFT JOIN empresas e ON e.id=b.empresa_id ORDER BY b.id DESC LIMIT 200")

    # ---------- interesados en contratar la plataforma ----------
    def pedir_demo(self, x):
        self._exige_datos(x.get("acepta_aviso"))
        correo = _texto(x.get("correo"), "tu correo", 120).lower()
        if "@" not in correo or any(c.isspace() or c in ",;<>" for c in correo):
            raise Error("Revisa el correo.")
        self._nuevo("interesados", fecha=datetime.now().isoformat(timespec="minutes"),
                    nombre=_texto(x.get("nombre"), "tu nombre", 80), empresa=_texto(x.get("empresa"), "tu empresa"),
                    telefono=_telefono(x.get("telefono")), correo=correo,
                    mensaje=str(x.get("mensaje") or "").strip()[:500])
        for a in self._q("SELECT correo FROM usuarios WHERE rol='admin' AND activo=1"):
            self.enviar(a["correo"], "SIVIA: una constructora pidió una demostración",
                        "Entra a SIVIA como administrador y abre «Interesados».")

    @staticmethod
    def _exige_datos(acepta):
        if acepta is not True:
            raise Error("Para contactarte acepta el aviso de privacidad.")

    def interesados(self, u):
        self._sesion_requerida(u, "admin")
        return self._q("SELECT * FROM interesados ORDER BY atendido, id DESC LIMIT 200")

    def atender_interesado(self, u, iid, atendido):
        self._sesion_requerida(u, "admin")
        self._cambia("interesados", iid, atendido=int(bool(atendido)))

    # ---------- planos ----------
    def lista_planos(self, u):
        self._sesion_requerida(u)
        if u["rol"] == "admin":
            return []
        if u["rol"] == "particular":
            filas = self._q("SELECT * FROM planos WHERE autor_id=? ORDER BY id DESC", u["id"])
        elif u["rol"] == "cuadrilla":      # solo los planos de lo que tiene asignado
            filas = self._q("SELECT * FROM planos WHERE id IN (SELECT plano_id FROM danos WHERE asignado_id=? "
                            "AND (empresa_id=? OR constructora_id=?)) ORDER BY id DESC",
                            u["id"], u["empresa_id"], u["empresa_id"])
        else:   # los de la empresa y los adjuntos a solicitudes que tiene abiertas
            filas = self._q("SELECT * FROM planos WHERE empresa_id=? OR id IN (SELECT plano_id FROM danos WHERE "
                            "constructora_id=?) ORDER BY id DESC", u["empresa_id"], u["empresa_id"])
        return [{"id": p["id"], "nombre": p["nombre"], "archivo": p["archivo"], "marcas": json.loads(p["marcas"]),
                 "editable": p["autor_id"] == u["id"] or bool(p["empresa_id"] and p["empresa_id"] == u["empresa_id"])}
                for p in filas]

    def guardar_plano(self, u, x):
        self._sesion_requerida(u, "particular", *EMPRESA)
        self.limitar(f"subida:{u['id']}", SUBIDAS_AL_DIA, 86400)
        rid = self._nuevo("planos", autor_id=u["id"], empresa_id=u["empresa_id"],
                          nombre=_texto(x.get("nombre"), "el nombre del plano"), archivo=self._imagen(x.get("imagen")))
        self._anota(u["empresa_id"], u, f"subió plano {rid}")
        return next(p for p in self.lista_planos(u) if p["id"] == rid)

    def marcar_plano(self, u, rid, marcas):
        plano = next((p for p in self.lista_planos(u) if p["id"] == rid), None)
        if not plano:
            raise Error("No existe ese plano.", 404)
        if not plano["editable"]:
            raise Error("Ese plano es de tu cliente: solo puedes verlo.", 403)
        try:
            assert isinstance(marcas, list) and len(marcas) <= 200
            limpias = [{"t": m["t"], "dano": m["dano"], "nota": str(m["nota"])[:300],
                        "p": [[float(a), float(b)] for a, b in m["p"][:500]]} for m in marcas]
            assert all(m["t"] in MARCAS and m["dano"] in DANOS and m["p"]
                       and all(0 <= v <= 1 for par in m["p"] for v in par) for m in limpias)
        except (AssertionError, KeyError, TypeError, ValueError):
            raise Error("Marcas no válidas.")
        self._cambia("planos", rid, marcas=json.dumps(limpias, ensure_ascii=False))
        return {**plano, "marcas": limpias}
