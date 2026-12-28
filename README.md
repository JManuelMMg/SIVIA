# SIVIA

Sistema Inteligente de Vigilancia de Infraestructura y Anomalías: registra daños en casas, obras y calles, y les da
seguimiento. Para particulares y constructoras de cualquier estado de México.

SIVIA es una ayuda para detectar y dar seguimiento. **No dictamina la seguridad de una construcción.**

| Rol | Qué puede hacer |
|---|---|
| Visitante | Usar la cámara sin guardar |
| Particular | Guardar daños, medir grietas, pedir revisión, aceptar cotización, marcar planos, imprimir la hoja |
| Supervisor | Atender solicitudes, cotizar, registrar obras y fotos del después |
| Dueño de constructora | Lo del supervisor, más resumen, equipo, datos de la empresa y bitácora |

## Arrancar

    pip install -r requirements.txt
    python app.py                 # http://127.0.0.1:8140

Con un archivo `.env` (ver `.env.example`) usa PostgreSQL y un bucket S3. Sin él, SQLite y disco.

Las constructoras no aparecen para los clientes hasta que las apruebes: `python verificar.py` las lista y
`python verificar.py 1` aprueba la 1.

## Probar con datos de ejemplo (solo local)

    python demo.py
    python app.py --datos datos_demo

Las cuentas y su contraseña están en `demo.py`.

## Publicarla

Necesita un proxy con HTTPS delante (Render, por ejemplo) y estas variables, además de las de `.env.example`:

    SIVIA_ESCUCHA=0.0.0.0
    SIVIA_DOMINIOS=tu.dominio        # en Render se toma solo

Orden de arranque: `python app.py` (toma el puerto de `PORT`).

Antes de abrirla al público falta: recuperación de contraseña, confirmación de correo, límite de registros por
persona y aviso de privacidad.

## Límites

- El detector sugiere daños de **calle**. Para concreto todavía no hay modelo: la persona elige.
- El 3D y la lectura de PDF bajan librerías de unpkg.com.
- No incluye cámaras de obra, plan de pago ni correos de aviso.

## Pruebas

    python -m pytest -q test_datos.py
