"""
Envío de los códigos de SIVIA. Con SMTP_HOST se mandan por correo; sin él, solo en esta PC, salen en la consola.

Variables: SMTP_HOST, SMTP_PORT (587 con STARTTLS, o 465), SMTP_USER, SMTP_PASSWORD, SMTP_DE (remitente).
"""
import os
import smtplib
import ssl
import sys
import threading
from email.message import EmailMessage


def mandar(para, asunto, texto):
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


def _en_segundo_plano(para, asunto, texto):
    # aparte: así la respuesta tarda lo mismo exista o no la cuenta
    def intento():
        try:
            mandar(para, asunto, texto)
        except Exception as e:
            print(f"No se pudo enviar un correo: {type(e).__name__}", file=sys.stderr)

    threading.Thread(target=intento, daemon=True).start()


def _en_consola(para, asunto, texto):
    print(f"\n--- correo sin enviar (no hay SMTP_HOST) ---\nPara: {para}\n{asunto}\n{texto}\n", flush=True)


def enviador(publicada):
    if os.environ.get("SMTP_HOST"):
        return _en_segundo_plano
    if publicada:
        raise SystemExit("Para publicar SIVIA configura el correo: SMTP_HOST, SMTP_USER y SMTP_PASSWORD.")
    return _en_consola
