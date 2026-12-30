# SIVIA

Sistema Inteligente de Vigilancia de Infraestructura y Anomalías: registra daños en casas, obras y calles, y les da
seguimiento. Para particulares y constructoras de cualquier estado de México.

SIVIA es una ayuda para detectar y dar seguimiento. **No dictamina la seguridad de una construcción.**

| Rol | Qué puede hacer |
|---|---|
| Visitante | Usar la cámara sin guardar, ver perfiles de constructoras y enlaces de seguimiento |
| Particular | Guardar daños, medir grietas (con regla o con una moneda en la foto), compartir el seguimiento, pedir revisión, aceptar cotización, marcar planos, imprimir la hoja |
| Cuadrilla | Ver sus trabajos en tarjetas con dirección y «Cómo llegar», medir y tomar la foto del después |
| Supervisor | Atender solicitudes, cotizar, asignar cuadrillas, registrar obras y fotos del después, denunciar |
| Dueño de constructora | Lo del supervisor, más resumen con embudo de solicitudes, equipo, perfil público con fotos y bitácora |
| Administrador | Aprobar constructoras o pedirles lo que falta, ver las cifras del negocio, atender denuncias, dar de baja cuentas y ver la bitácora (entra con código por correo) |

Para vender: página «Para constructoras» con pedido de demostración, cotización por conceptos con garantía (se guarda en
PDF), agenda de visitas, calificaciones de clientes y exportación a Excel. La cotización se puede empezar desde una plantilla por tipo de daño.

Se puede instalar en el celular (es una PWA). Sin conexión solo abre la página: los datos y las fotos no se guardan en
el equipo.

Incluye un tutorial paso a paso y un asistente («Siv») que responde con textos preparados; no usa IA.

## Arrancar

    pip install -r requirements.txt
    python app.py                 # http://127.0.0.1:8140

Con un archivo `.env` (ver `.env.example`) usa PostgreSQL y un bucket S3. Sin él, SQLite y disco.

Las constructoras no aparecen para los clientes hasta que alguien las apruebe. Para tener un **administrador** que lo
haga desde la página: crea una cuenta normal, confirma su correo y ejecuta `python admin.py correo@ejemplo.com`.
El administrador no ve registros, fotos ni planos de nadie, salvo la foto de una denuncia (queda en la bitácora). (`python verificar.py` sigue sirviendo por consola.)

## Probar con datos de ejemplo (solo local)

    python demo.py
    python app.py --datos datos_demo

Las cuentas y su contraseña están en `demo.py`.

## Publicarla

En Render: New > Blueprint con este repositorio (`render.yaml`); pide las variables al crearlo. El plan gratuito
bloquea SMTP, así que el correo va por HTTPS con Brevo (`BREVO_API_KEY` y `SMTP_DE`).

Necesita un proxy con HTTPS delante (Render, por ejemplo) y estas variables, además de las de `.env.example`:

    SIVIA_ESCUCHA=0.0.0.0
    SIVIA_DOMINIOS=tu.dominio        # en Render se toma solo

Orden de arranque: `python app.py` (toma el puerto de `PORT`).

Además hacen falta el correo (`BREVO_API_KEY` o `SMTP_*`) y los datos del aviso de privacidad (`SIVIA_RESPONSABLE`, `SIVIA_CONTACTO`):
sin ellos no arranca publicada. Antes de abrirla, que alguien con conocimiento legal revise el aviso, y comprueba que
el límite por persona vea la dirección real del visitante (`SIVIA_PROXIES`, saltos de proxy; por defecto 1).

## Cuentas y límites

- El correo se confirma con un código de 6 números (30 minutos, 5 intentos); con el mismo medio se recupera la
  contraseña, y al cambiarla se cierran las sesiones abiertas.
- Por dirección: 5 cuentas nuevas al día, 60 fotos analizadas y 10 intentos de recuperación por hora.
- Por cuenta: 50 fotos o planos al día y 3 códigos por hora.

## Qué se mide

- **Embudo de cada constructora** (90 días): recibidas, cotizadas, contratadas, atendidas y tiempo de respuesta. Sale de
  la tabla `eventos`, que empezó el 30 de diciembre de 2026; lo anterior no aparece.
- **Recorrido para reportar** (30 días, solo administrador): cuántas veces se abrió la cámara, se tomó foto, se guardó y
  se pidió revisión. Son conteos por día, sin saber de quién.
- **Atrasos**: solicitudes con más de 24 horas sin respuesta, en el resumen de la constructora.
- **Recomendación (NPS)**: una pregunta de 0 a 10, una sola vez, a clientes y dueños con un trabajo terminado.
- **Espacio en fotos**: lo subido desde esa misma fecha.
- `GET /api/salud` responde 200 si la base contesta; sirve para un vigilante de disponibilidad.

## Avisos

Cada cambio deja un aviso en la campana de la cuenta y, si la persona no los apagó, un correo. Ninguno lleva dirección,
teléfono ni fotos: solo el folio. Los códigos de acceso se envían siempre.

## Límites

- La medida de una grieta con foto es aproximada: la moneda y la grieta deben estar en el mismo plano.
- El detector sugiere daños de **calle**. Para concreto todavía no hay modelo: la persona elige.
- La lectura de PDF baja librerías de unpkg.com.
- No incluye cámaras de obra ni plan de pago.

## Pruebas

    python -m pytest -q test_datos.py

GitHub las corre en cada cambio (`.github/workflows/pruebas.yml`).

## Licencia y créditos

Copyright (C) 2026 SIVIA. Programa libre con licencia **GNU AGPL-3.0** (ver `LICENSE`), sin garantía. Si publicas una
versión modificada como servicio, debes ofrecer su código a quienes la usen y cambiar el enlace al pie de la página.

- Detector: YOLO11s de [Ultralytics](https://github.com/ultralytics/ultralytics), AGPL-3.0, entrenado por el equipo.
- Imágenes de entrenamiento: RDD2022 (Arya et al., 2022), CC BY 4.0; fotos de Mapillary y sus autores, CC BY-SA 4.0; y
  etiquetas del equipo.
- La licencia no cubre los datos, fotos ni planos que suben las personas.
