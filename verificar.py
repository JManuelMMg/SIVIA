"""
Aprobar o suspender constructoras (tarea del equipo SIVIA). Revisa antes su constancia fiscal y su teléfono.

  python verificar.py               lista las empresas
  python verificar.py 3             aprueba la 3
  python verificar.py 3 --suspender
"""
import argparse

import app
import datos

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("empresa", nargs="?", type=int)
ap.add_argument("--suspender", action="store_true")
ap.add_argument("--datos", help="carpeta local; sin esto usa la base de .env")
a = ap.parse_args()
p = datos.Plataforma(*app.configuracion(a.datos))
if a.empresa:
    p.verificar(a.empresa, not a.suspender)
for e in p._q("SELECT * FROM empresas ORDER BY id"):
    print(f"{e['id']:>3}  {'verificada' if e['verificada'] else 'PENDIENTE '}  {e['nombre']}  "
          f"({e['estado']}: {e['municipios']})  tel. {e['telefono']}")
