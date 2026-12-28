"""
Convierte una cuenta ya creada y confirmada en administradora de SIVIA (aprueba constructoras).

  python admin.py correo@ejemplo.com        usa la base de .env
"""
import argparse

import app
import datos

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("correo")
ap.add_argument("--datos", help="carpeta local; sin esto usa la base de .env")
a = ap.parse_args()
try:
    u = datos.Plataforma(*app.configuracion(a.datos)).hacer_admin(a.correo)
except datos.Error as e:
    raise SystemExit(str(e))
print(f"{u['nombre']} ({u['correo']}) ahora es administrador. Que cierre sesión y vuelva a entrar.")
