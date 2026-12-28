"""
Envío de los códigos de SIVIA. Dos formas; sin ninguna, solo en esta PC, salen en la consola.

  Por HTTPS (Render gratuito bloquea SMTP): BREVO_API_KEY y SMTP_DE (remitente verificado en Brevo).
  Por SMTP: SMTP_HOST, SMTP_PORT (587 con STARTTLS, o 465), SMTP_USER, SMTP_PASSWORD, SMTP_DE.
"""
import json
import os
import re
import smtplib
import ssl
import sys
import threading
import urllib.error
import urllib.request
from email.message import EmailMessage


def _por_brevo(para, asunto, texto):
    cuerpo = {"sender": {"email": os.environ["SMTP_DE"], "name": "SIVIA"}, "to": [{"email": para}],
              "subject": asunto, "textContent": texto}
    pedido = urllib.request.Request("https://api.brevo.com/v3/smtp/email", data=json.dumps(cuerpo).encode(),
                                    headers={"api-key": os.environ["BREVO_API_KEY"],
                                             "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(pedido, timeout=20):
        pass


def mandar(para, asunto, texto):
    if os.environ.get("BREVO_API_KEY"):
        return _por_brevo(para, asunto, texto)
    m = EmailMessage()
    m["From"] = os.environ.get("SMTP_DE") or os.environ["SMTP_USER"]
    m["To"], m["Subject"] = para, asunto
    m.set_content(texto)
    puerto = int(os.environ.get("SMTP_PORT") or 587)
    contexto = ssl.create_default_context()
    if puerto == 465:
        conexion = smtplib.SMTP_SSL(os.environ["SMTP_HOST"], puerto, timeout=20, context=contexto)
    else:
        conexion = smtplib.SMTP(os.environ["SMTP_HOST"], puerto, timeout=20)
    with conexion as s:
        if puerto != 465:
            s.starttls(context=contexto)
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        s.send_message(m)


def _motivo(e):
    """El porqué que da el proveedor (p. ej. llave inválida o remitente sin verificar), sin direcciones de correo."""
    detalle = ""
    if isinstance(e, urllib.error.HTTPError):
        detalle = f" {e.code} {e.read(400).decode('utf-8', 'replace')}"
    elif isinstance(e, smtplib.SMTPResponseException):
        detalle = f" {e.smtp_code}"
    return type(e).__name__ + re.sub(r"[\w.+-]+@[\w.-]+", "<correo>", detalle)


def _en_segundo_plano(para, asunto, texto):
    # aparte: así la respuesta tarda lo mismo exista o no la cuenta
    def intento():
        try:
            mandar(para, asunto, texto)
        except Exception as e:
            print(f"No se pudo enviar un correo: {_motivo(e)}", file=sys.stderr, flush=True)

    threading.Thread(target=intento, daemon=True).start()


def _en_consola(para, asunto, texto):
    print(f"\n--- correo sin enviar (no hay correo configurado) ---\nPara: {para}\n{asunto}\n{texto}\n", flush=True)


def enviador(publicada):
    if os.environ.get("BREVO_API_KEY") or os.environ.get("SMTP_HOST"):
        return _en_segundo_plano
    if publicada:
        raise SystemExit("Para publicar SIVIA configura el correo: BREVO_API_KEY y SMTP_DE, o SMTP_HOST, SMTP_USER y SMTP_PASSWORD.")
    return _en_consola
