"""
Cuentas y datos DE EJEMPLO para probar cada rol en tu PC. No usar con datos reales.

  python demo.py                 los crea en datos_demo/
  python app.py --datos datos_demo
"""
import argparse
import base64
import io
from pathlib import Path

from PIL import Image, ImageDraw

import datos

CLAVE = "demo-sivia-2026"
CUENTAS = {"Particular": "ana@ejemplo.test", "Dueño de constructora": "dario@ejemplo.test",
           "Supervisor": "sam@ejemplo.test", "Cuadrilla": "carla@ejemplo.test",
           "Administrador": "adm@ejemplo.test"}


def dibujo(color):
    im = Image.new("RGB", (900, 650), color)
    d = ImageDraw.Draw(im)
    d.line([(120, 90), (330, 260), (300, 390), (560, 580)], fill=(40, 40, 40), width=7)
    b = io.BytesIO()
    im.save(b, "JPEG")
    return base64.b64encode(b.getvalue()).decode()


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--datos", default=str(Path(__file__).resolve().parent / "datos_demo"))
a = ap.parse_args()
p = datos.Plataforma(a.datos)
if p._uno("SELECT 1 FROM usuarios LIMIT 1"):
    raise SystemExit("Ya hay cuentas en esa carpeta; no toco nada.")

ana = p.registrar("Ana (ejemplo)", CUENTAS["Particular"], CLAVE, acepta_aviso=True)
dario = p.alta_constructora("Constructora Ladera (ejemplo)", "Jalisco", "Zapopan, Guadalajara", "3300000000",
                            "Darío (ejemplo)", CUENTAS["Dueño de constructora"], CLAVE, acepta_aviso=True,
                            rfc="XAXX010101000", especialidades=["Grietas y resanes", "Óxido y varilla expuesta"])
p._q("UPDATE usuarios SET correo_ok=1")   # cuentas de ejemplo: sin correo que confirmar
ana = p.usuario(ana["id"])
p.verificar(dario["empresa_id"])
dario = p.usuario(dario["id"])
sam = p.agregar_personal(dario, "Sam (ejemplo)", CUENTAS["Supervisor"], CLAVE)
carla = p.agregar_personal(dario, "Carla (ejemplo)", CUENTAS["Cuadrilla"], CLAVE, "cuadrilla")
adm = p.registrar("Admin (ejemplo)", CUENTAS["Administrador"], CLAVE, acepta_aviso=True)
p._q("UPDATE usuarios SET correo_ok=1")
p.hacer_admin(CUENTAS["Administrador"])


def guarda(u, tipo, donde, **k):
    return p.guardar_dano(u, {"dano": tipo, "donde": donde, "estado": "Jalisco", "municipio": "Zapopan",
                              "foto": dibujo((190, 184, 172)), **k})


for titulo, color in (("Losa reparada (ejemplo)", (176, 190, 180)), ("Muro resanado (ejemplo)", (200, 184, 160))):
    p.agregar_trabajo(dario, titulo, dibujo(color))
grieta = guarda(ana, "Grieta", "Muro de la sala")
p.accion(ana, grieta["id"], "medida", {"mm": 1.0})
guarda(ana, "Bache", "Frente al número 12")
techo = guarda(ana, "Se ve el fierro", "Losa del patio")
p.accion(ana, techo["id"], "pedir", {"empresa_id": dario["empresa_id"], "telefono": "3311112222", "acepto": True})
muro = guarda(ana, "Grieta", "Barda del jardín", nota="Está desde las lluvias")
p.accion(ana, muro["id"], "pedir", {"empresa_id": dario["empresa_id"], "telefono": "3311112222", "acepto": True})
p.accion(dario, muro["id"], "aceptar", {})
p.accion(dario, muro["id"], "cotizar", {"conceptos": [{"concepto": "Sellado de la grieta", "cantidad": 4, "precio": 350}],
                                        "dias": 2, "garantia": 6})
obra = p.crear_obra(dario, "Repavimentación Av. Central (ejemplo)", "Zapopan")
tapa = guarda(dario, "Coladera sin tapa", "Cruce con la calle 3", obra_id=obra["id"])
p.accion(sam, tapa["id"], "asignar", {"usuario_id": carla["id"]})
p.denunciar(dario, techo["id"], "Foto de ejemplo para revisar")
print("Listo. Contraseña de todas las cuentas: la constante CLAVE de este archivo.")
for rol, correo in CUENTAS.items():
    print(f"  {rol:<24}{correo}")
