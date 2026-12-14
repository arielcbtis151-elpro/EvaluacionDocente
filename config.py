import os


def _env(nombre, defecto=""):
    return os.environ.get(nombre, defecto)


SECRET_KEY = _env("SECRET_KEY")
ADMIN_PASSWORD_HASH = _env("ADMIN_PASSWORD_HASH")
PEPPER = _env("PEPPER")
DOMINIO_PERMITIDO = _env("DOMINIO_PERMITIDO")
DATABASE_URL = _env("DATABASE_URL")          # vacío = SQLite local
PRODUCCION = _env("PRODUCCION") == "1"

# Correo por SMTP (planes de paga o tu computadora)
SMTP_HOST = _env("SMTP_HOST")
SMTP_PORT = int(_env("SMTP_PORT", "587"))
SMTP_USER = _env("SMTP_USER")
SMTP_PASS = _env("SMTP_PASS")
SMTP_FROM = _env("SMTP_FROM")

# Correo por API HTTPS (funciona en Render gratis)
BREVO_API_KEY = _env("BREVO_API_KEY")
MAIL_REMITENTE = _env("MAIL_REMITENTE")

# Valores de tu computadora. Este archivo NO se sube a GitHub.
try:
    from config_local import *  # noqa: F401,F403
except ImportError:
    pass