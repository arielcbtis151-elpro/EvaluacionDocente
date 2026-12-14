import hashlib
import hmac
import re
import secrets
import smtplib
import time
import json
import os
import urllib.request
from email.message import EmailMessage
from functools import wraps

from flask import (Blueprint, redirect, render_template, request,
                   session, url_for)

import config

identidad = Blueprint("identidad", __name__)

CODIGO_VIGENCIA = 600   # 10 minutos
MAX_INTENTOS = 5
_registro = {}          # límite de envíos en memoria


# ---------- Utilidades ----------
def normalizar(correo):
    return correo.strip().lower()


def firmar(texto):
    return hmac.new(config.PEPPER.encode(), texto.encode(),
                    hashlib.sha256).hexdigest()


def huella(correo):
    return firmar("correo:" + normalizar(correo))


def correo_valido(correo):
    if len(correo) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo):
        return False
    dominio = getattr(config, "DOMINIO_PERMITIDO", "")
    return not dominio or correo.endswith("@" + dominio.lower())


def limitar(clave, maximo, ventana):
    """True si todavía puede intentar; False si ya excedió el límite."""
    ahora = time.time()
    intentos = [t for t in _registro.get(clave, []) if ahora - t < ventana]
    if len(intentos) >= maximo:
        _registro[clave] = intentos
        return False
    intentos.append(ahora)
    _registro[clave] = intentos
    return True


def enviar_correo(destino, asunto, texto, codigo=""):
    # 1) Opción recomendada para Render (API HTTP, gratis y sin bloqueo de puertos)
    api_key = os.environ.get("RESEND_API_KEY") or getattr(config, "RESEND_API_KEY", "")
    if api_key:
        remitente = (
            os.environ.get("EMAIL_FROM")
            or getattr(config, "EMAIL_FROM", "")
            or "onboarding@resend.dev"
        )
        payload = json.dumps({
            "from": remitente,
            "to": [destino],
            "subject": asunto,
            "text": texto,
        }).encode("utf-8")

        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status in (200, 201):
                    return True
                print("Error al enviar correo (Resend):", resp.status, resp.read())
                return False
        except Exception as error:
            print("Error al enviar correo (Resend):", error)
            return False

    # 2) Opción SMTP (solo para tu computadora local)
    if getattr(config, "SMTP_HOST", ""):
        msg = EmailMessage()
        msg["Subject"] = asunto
        msg["From"] = config.SMTP_FROM
        msg["To"] = destino
        msg.set_content(texto)
        try:
            with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as s:
                s.starttls()
                s.login(config.SMTP_USER, config.SMTP_PASS)
                s.send_message(msg)
            return True
        except Exception as error:
            print("Error al enviar correo (SMTP):", error)
            return False

    # 3) Modo prueba (si no hay ninguna credencial configurada)
    print(f"[MODO PRUEBA] Código de verificación: {codigo}")
    return True


def enviar_codigo(destino, codigo):
    asunto = "Tu código de verificación · Evaluación docente"
    texto = (
        f"Tu código es: {codigo}\n\n"
        "Vence en 10 minutos. Si no lo solicitaste, ignora este mensaje."
    )
    return enviar_correo(destino, asunto, texto, codigo)


def verificado_requerido(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if not session.get("huella"):
            return redirect(url_for("index"))
        return vista(*args, **kwargs)
    return envoltura


# ---------- Rutas ----------
@identidad.route("/correo", methods=["POST"])
def correo():
    c = normalizar(request.form.get("correo", ""))
    if not correo_valido(c):
        return render_template(
            "load.html", error="Escribe un correo válido"
            + (f" de @{config.DOMINIO_PERMITIDO}"
               if getattr(config, "DOMINIO_PERMITIDO", "") else "") + "."), 400

    h = huella(c)
    if not (limitar("ip:" + str(request.remote_addr), 300, 3600)
            and limitar("mail:" + h, 3, 3600)):
        return render_template(
            "load.html",
            error="Demasiados intentos. Espera un rato e inténtalo de nuevo."), 429

    codigo = f"{secrets.randbelow(10**6):06d}"
    if not enviar_codigo(c, codigo):
        return render_template(
            "load.html",
            error="No se pudo enviar el correo. Inténtalo más tarde."), 500

    session["pendiente"] = {
        "h": h,
        "c": firmar(h + ":" + codigo),
        "exp": time.time() + CODIGO_VIGENCIA,
        "n": 0,
    }
    return redirect(url_for("identidad.codigo"))


@identidad.route("/codigo", methods=["GET", "POST"])
def codigo():
    pend = session.get("pendiente")
    if not pend or pend["exp"] < time.time():
        session.pop("pendiente", None)
        return redirect(url_for("index"))

    error = None
    if request.method == "POST":
        pend["n"] += 1
        intento = re.sub(r"\D", "", request.form.get("codigo", ""))

        if hmac.compare_digest(firmar(pend["h"] + ":" + intento), pend["c"]):
            session.pop("pendiente", None)
            session["huella"] = pend["h"]
            session.permanent = True
            return redirect(url_for("index"))

        if pend["n"] >= MAX_INTENTOS:
            session.pop("pendiente", None)
            return render_template(
                "load.html",
                error="Demasiados intentos fallidos. Pide un código nuevo."), 429

        session["pendiente"] = pend
        error = "Código incorrecto."

    return render_template("codigo.html", error=error)


@identidad.route("/salir")
def salir():
    """Para equipos compartidos: cierra la verificación del alumno."""
    session.pop("huella", None)
    session.pop("pendiente", None)
    return redirect(url_for("index"))