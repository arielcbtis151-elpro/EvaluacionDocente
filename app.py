import os
import sqlite3
from datetime import date

from flask import (Flask, render_template, request, redirect, url_for,
                   make_response, g, jsonify, session)

import config
from admin import registrar_admin
from identidad import identidad, verificado_requerido

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 2,  # sesiones de 2 horas
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "evaluaciones.db")
SCHEMA = os.path.join(BASE_DIR, "schema.sql")
COOKIE_DURACION = 60 * 60 * 24 * 180  # 180 días

CARRERAS = {
    "1ro": ["Arquitectura de Software", "Recursos Humanos", "Contabilidad",
            "Enfermeria", "Robotica y Automatizacion",
            "Inteligencia de negocios", "Programacion"],
    "3ro": ["Programacion", "Contabilidad", "Enfermeria",
            "Robotica y Automatizacion", "Recursos Humanos"],
    "5to": ["Programacion", "Mantenimiento", "Enfermeria",
            "Contabilidad", "Recursos Humanos"],
}

OPC4 = {"si", "no", "casi", "aveces"}
PREGUNTAS = {
    "puntualidad": OPC4,
    "dominar": {"si", "no", "cd"},
    "part": OPC4,
    "respeto": OPC4,
    "temas": OPC4,
    "dudas": OPC4,
    "orden": OPC4,
    "cal": OPC4,
    "evaluacion": OPC4,
    "ap": {"si", "maso", "poco", "no"},
}
ABIERTAS = ["pa1", "pa2", "pa3", "pa4", "pa5"]


# ---------- Base de datos ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def cerrar_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DATABASE) as db:
        with open(SCHEMA, encoding="utf-8") as f:
            db.executescript(f.read())


# ---------- Utilidades ----------
def mensaje(titulo, texto, codigo=200, exito=False):
    return render_template("mensaje.html", titulo=titulo, texto=texto,
                           exito=exito), codigo


def cookie_nombre(profesor_id):
    return f"evaluado_{profesor_id}"


def buscar_profesor(profesor_id, semestre, carrera):
    return get_db().execute(
        "SELECT id, nombre FROM profesores "
        "WHERE id = ? AND semestre = ? AND carrera = ?",
        (profesor_id, semestre, carrera),
    ).fetchone()


# ---------- Rutas ----------
@app.route("/")
def index():
    if not session.get("huella"):
        return render_template("load.html")
    return render_template("index.html")



@app.route("/api/profesores")
def api_profesores():
    semestre = request.args.get("semestre", "")
    carrera = request.args.get("carrera", "")
    filas = get_db().execute(
        "SELECT id, nombre FROM profesores "
        "WHERE semestre = ? AND carrera = ? ORDER BY nombre",
        (semestre, carrera),
    ).fetchall()
    return jsonify([{"id": f["id"], "nombre": f["nombre"]} for f in filas])


@app.route("/form.html")
@verificado_requerido
def form():
    semestre = request.args.get("semestre", "")
    carrera = request.args.get("carrera", "")
    profesor_id = request.args.get("profesor", "")

    profesor = buscar_profesor(profesor_id, semestre, carrera)
    if profesor is None:
        return redirect(url_for("index"))

    ya = get_db().execute(
        "SELECT 1 FROM participaciones WHERE huella = ? AND profesor_id = ?",
        (session["huella"], profesor["id"])).fetchone()
    if ya or request.cookies.get(cookie_nombre(profesor["id"])):
        return mensaje("Ya contestaste",
                       "Ya evaluaste a este profesor. ¡Gracias!")

    return render_template("form.html", semestre=semestre, carrera=carrera,
                           profesor_id=profesor["id"],
                           profesor_nombre=profesor["nombre"])


@app.route("/enviar", methods=["POST"])
@verificado_requerido
def enviar():
    semestre = request.form.get("semestre", "")
    carrera = request.form.get("carrera", "")
    profesor_id = request.form.get("profesor_id", "")

    profesor = buscar_profesor(profesor_id, semestre, carrera)
    if profesor is None:
        return mensaje("Datos inválidos",
                       "Profesor, semestre o carrera no válidos. Vuelve a empezar.",
                       400)

    if request.cookies.get(cookie_nombre(profesor["id"])):
        return mensaje("Ya contestaste",
                       "Ya evaluaste a este profesor desde este navegador.", 403)

    datos = {}

    for campo, validos in PREGUNTAS.items():
        valor = request.form.get(campo)
        if valor not in validos:
            return mensaje("Evaluación incompleta",
                           "Faltan preguntas por contestar. Regresa y completa todas.",
                           400)
        datos[campo] = valor

    for campo in ABIERTAS:
        valor = request.form.get(campo, "").strip()
        if not valor or len(valor) > 500:
            return mensaje("Evaluación incompleta",
                           "Todas las preguntas abiertas son obligatorias "
                           "(máximo 500 caracteres).", 400)
        datos[campo] = valor

    # Solo la fecha, sin hora: evita enlazar una evaluación con una huella
    datos["fecha"] = date.today().isoformat()

    columnas = ["profesor_id", "semestre", "carrera"] + list(datos.keys())
    valores = [profesor["id"], semestre, carrera] + list(datos.values())
    marcadores = ", ".join("?" for _ in columnas)

    db = get_db()
    try:
        db.execute("INSERT INTO participaciones (huella, profesor_id) VALUES (?, ?)",
                   (session["huella"], profesor["id"]))
        db.execute(
            f"INSERT INTO evaluaciones ({', '.join(columnas)}) VALUES ({marcadores})",
            valores)
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return mensaje("Ya contestaste",
                       "Ya evaluaste a este profesor.", 403)

    resp = make_response(redirect(url_for("gracias")))
    resp.set_cookie(cookie_nombre(profesor["id"]), "1",
                    max_age=COOKIE_DURACION, httponly=True, samesite="Lax")
    return resp


@app.route("/gracias")
def gracias():
    return mensaje("¡Gracias por tu evaluación!",
                   "Tu opinión se envió de forma anónima y ayudará a mejorar la enseñanza.",
                   exito=True)


# ---------- Arranque (SIEMPRE al final del archivo) ----------
registrar_admin(app, get_db, CARRERAS, DATABASE)
app.register_blueprint(identidad)

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=False)
    