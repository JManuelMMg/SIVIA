"""
Dónde viven las fotos (disco o bucket S3) y los secretos de esta PC (.env, que nunca se sube a GitHub).
"""
import os
from pathlib import Path


def cargar_env(archivo=Path(__file__).resolve().parent / ".env"):
    """Lee CLAVE=valor de .env sin pisar lo que ya venga del entorno."""
    if not archivo.exists():
        return
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        clave, igual, valor = linea.strip().partition("=")
        if igual and not clave.startswith("#"):
            os.environ.setdefault(clave.strip(), valor.strip().strip('"'))


class Disco:
    def __init__(self, carpeta):
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)

    def guardar(self, nombre, contenido):
        (self.carpeta / nombre).write_bytes(contenido)

    def leer(self, nombre):
        return (self.carpeta / nombre).read_bytes()

    def borrar(self, nombre):
        (self.carpeta / nombre).unlink(missing_ok=True)


class S3:
    """Las fotos son privadas: el navegador nunca ve el bucket, las sirve el servidor tras revisar permisos."""

    def __init__(self, cliente, bucket, prefijo="sivia/"):
        self.cliente, self.bucket, self.prefijo = cliente, bucket, prefijo

    def guardar(self, nombre, contenido):
        self.cliente.put_object(Bucket=self.bucket, Key=self.prefijo + nombre, Body=contenido,
                                ContentType="image/jpeg")

    def leer(self, nombre):
        return self.cliente.get_object(Bucket=self.bucket, Key=self.prefijo + nombre)["Body"].read()

    def borrar(self, nombre):
        self.cliente.delete_object(Bucket=self.bucket, Key=self.prefijo + nombre)


def del_entorno():
    """El bucket configurado en el entorno, o None para usar el disco."""
    if not os.environ.get("AWS_ENDPOINT_URL_S3"):
        return None
    import boto3
    from botocore.config import Config
    cliente = boto3.client("s3", endpoint_url=os.environ["AWS_ENDPOINT_URL_S3"],
                           config=Config(s3={"addressing_style": "path"}, connect_timeout=10, read_timeout=30))
    return S3(cliente, os.environ.get("SIVIA_BUCKET", "img"))
