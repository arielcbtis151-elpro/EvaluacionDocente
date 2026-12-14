import csv
import io
import secrets
import time
import os
from datetime import datetime
from functools import wraps

from flask import (Blueprint, Response, abort, flash, redirect,
                   render_template, request, send_file, session, url_for)
from werkzeug.security import check_password_hash

import config

admin = Blueprint("admin", __name__, url_prefix="/admin")

_get_db = None
_carreras = {}
_db_path = ""
POR_PAGINA = 25
INTENTOS = {}  # ip -> (fallos, bloqueado_hasta)

SI_NO = {"si": "Sí", "no": "No", "casi": "Casi siempre", "aveces": "A veces"}
PREGUNTAS_INFO = [
    ("puntualidad", "1. Cumple los horarios de clase", SI_NO),
    ("dominar", "2. Domina la materia",
     {"si": "Sí", "no": "No", "cd": "Con dificultades"}),
    ("part", "3. Fomenta la participación", SI_NO),
    ("respeto", "4. Respeta a los alumnos", SI_NO),
    ("temas", "5. Explica con claridad", SI_NO),
    ("dudas", "6. Resuelve dudas", SI_NO),
    ("orden", "7. Mantiene el orden", SI_NO),
    ("cal", "8. Califica y retroalimenta a tiempo", SI_NO),
    ("evaluacion", "9. Da a conocer criterios de evaluación", SI_NO),
    ("ap", "10. Aprendizaje logrado",
     {"si": "Mucho", "maso": "Lo esperado", "poco": "Poco",
      "no": "Muy poco o nada"}),
]
ABIERTAS_INFO = [
    ("pa1", "Lo que más les gusta"),
    ("pa2", "Aspectos a mejorar"),
    ("pa3", "Relación maestro-alumnos"),
    ("pa4", "Actividad o clase más útil"),
    ("pa5", "Sugerencias"),
]


def registrar_admin(app, get_db, carreras, db_path):
    global _get_db, _carreras, _db_path
    _get_db, _carreras, _db_path = get_db, carreras, db_path
    app.register_blueprint(admin)


# ---------- Seguridad ----------
def token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


@admin.context_processor
def contexto():
    return {"csrf_token": token}


@admin.before_request
def revisar_csrf():
    if request.method == "POST":
        enviado = request.form.get("csrf", "")
        if not secrets.compare_digest(enviado, session.get("csrf", "")):
            abort(400)


def login_required(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin.login"))
        return vista(*args, **kwargs)
    return envoltura


@admin.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        ip = request.remote_addr
        ahora = time.time()
        fallos, hasta = INTENTOS.get(ip, (0, 0))

        if hasta > ahora:
            flash("Demasiados intentos. Espera unos minutos.", "error")
        elif check_password_hash(config.ADMIN_PASSWORD_HASH,
                                 request.form.get("password", "")):
            INTENTOS.pop(ip, None)
            session.clear()
            session["admin"] = True
            session["csrf"] = secrets.token_hex(16)
            session.permanent = True
            return redirect(url_for("admin.panel"))
        else:
            fallos += 1
            INTENTOS[ip] = (0, ahora + 300) if fallos >= 5 else (fallos, 0)
            flash("Contraseña incorrecta.", "error")
    return render_template("admin/login.html")


@admin.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("admin.login"))


# ---------- Panel ----------
@admin.route("/")
@login_required
def panel():
    db = _get_db()
    total_eval = db.execute("SELECT COUNT(*) FROM evaluaciones").fetchone()[0]
    filas = db.execute("""
        SELECT p.id, p.nombre, p.semestre, p.carrera, COUNT(e.id) AS total
        FROM profesores p LEFT JOIN evaluaciones e ON e.profesor_id = p.id
        GROUP BY p.id ORDER BY p.semestre, p.carrera, p.nombre
    """).fetchall()
    sin_eval = sum(1 for f in filas if f["total"] == 0)
    return render_template("admin/panel.html", total_eval=total_eval,
                           total_prof=len(filas), sin_eval=sin_eval,
                           filas=filas)


# ---------- Profesores ----------
def todas_las_carreras():
    return sorted({c for lista in _carreras.values() for c in lista})


@admin.route("/profesores")
@login_required
def profesores():
    sem = request.args.get("semestre", "")
    car = request.args.get("carrera", "")
    donde, params = [], []
    if sem:
        donde.append("p.semestre = ?")
        params.append(sem)
    if car:
        donde.append("p.carrera = ?")
        params.append(car)
    clausula = ("WHERE " + " AND ".join(donde)) if donde else ""

    filas = _get_db().execute(f"""
        SELECT p.id, p.nombre, p.semestre, p.carrera, COUNT(e.id) AS total
        FROM profesores p LEFT JOIN evaluaciones e ON e.profesor_id = p.id
        {clausula}
        GROUP BY p.id ORDER BY p.semestre, p.carrera, p.nombre
    """, params).fetchall()
    return render_template("admin/profesores.html", filas=filas,
                           carreras=_carreras, todas=todas_las_carreras(),
                           sem=sem, car=car)


@admin.route("/profesores/agregar", methods=["POST"])
@login_required
def agregar_profesor():
    nombre = " ".join(request.form.get("nombre", "").split())
    sem = request.form.get("semestre", "")
    car = request.form.get("carrera", "")
    destino = redirect(url_for("admin.profesores", semestre=sem, carrera=car))

    if not 2 <= len(nombre) <= 80:
        flash("El nombre debe tener entre 2 y 80 caracteres.", "error")
        return destino
    if car not in _carreras.get(sem, []):
        flash("Semestre o carrera no válidos.", "error")
        return destino

    db = _get_db()
    existe = db.execute(
        "SELECT 1 FROM profesores WHERE nombre = ? AND semestre = ? AND carrera = ?",
        (nombre, sem, car)).fetchone()
    if existe:
        flash("Ese profesor ya existe en ese semestre y carrera.", "error")
        return destino

    db.execute("INSERT INTO profesores (nombre, semestre, carrera) VALUES (?, ?, ?)",
               (nombre, sem, car))
    db.commit()
    flash(f"Profesor agregado: {nombre}", "ok")
    return destino


@admin.route("/profesores/<int:pid>/editar", methods=["POST"])
@login_required
def editar_profesor(pid):
    nombre = " ".join(request.form.get("nombre", "").split())
    if not 2 <= len(nombre) <= 80:
        flash("El nombre debe tener entre 2 y 80 caracteres.", "error")
    else:
        db = _get_db()
        db.execute("UPDATE profesores SET nombre = ? WHERE id = ?", (nombre, pid))
        db.commit()
        flash("Nombre actualizado.", "ok")
    return redirect(request.referrer or url_for("admin.profesores"))


@admin.route("/profesores/<int:pid>/eliminar", methods=["POST"])
@login_required
def eliminar_profesor(pid):
    db = _get_db()
    db.execute("DELETE FROM evaluaciones WHERE profesor_id = ?", (pid,))
    db.execute("DELETE FROM profesores WHERE id = ?", (pid,))
    db.execute("DELETE FROM participaciones WHERE profesor_id = ?", (pid,))
    db.commit()
    flash("Profesor eliminado junto con sus evaluaciones.", "ok")
    return redirect(request.referrer or url_for("admin.profesores"))


# ---------- Resultados por profesor ----------
@admin.route("/profesores/<int:pid>/resultados")
@login_required
def resultados(pid):
    db = _get_db()
    prof = db.execute("SELECT * FROM profesores WHERE id = ?", (pid,)).fetchone()
    if prof is None:
        abort(404)

    total = db.execute("SELECT COUNT(*) FROM evaluaciones WHERE profesor_id = ?",
                       (pid,)).fetchone()[0]

    stats = []
    for campo, titulo, opciones in PREGUNTAS_INFO:
        cuentas = dict(db.execute(
            f"SELECT {campo}, COUNT(*) FROM evaluaciones "
            f"WHERE profesor_id = ? GROUP BY {campo}", (pid,)).fetchall())
        barras = []
        for clave, etiqueta in opciones.items():
            n = cuentas.get(clave, 0)
            pct = round(n * 100 / total, 1) if total else 0
            barras.append((etiqueta, n, pct))
        stats.append((titulo, barras))

    filas = db.execute("SELECT * FROM evaluaciones WHERE profesor_id = ? "
                       "ORDER BY id DESC", (pid,)).fetchall()
    comentarios = [(titulo, [f[campo] for f in filas])
                   for campo, titulo in ABIERTAS_INFO]

    return render_template("admin/resultados.html", prof=prof, total=total,
                           stats=stats, comentarios=comentarios)


# ---------- Evaluaciones ----------
@admin.route("/evaluaciones")
@login_required
def evaluaciones():
    db = _get_db()
    prof = request.args.get("profesor", "")
    sem = request.args.get("semestre", "")
    car = request.args.get("carrera", "")
    pagina = max(request.args.get("pagina", 1, type=int), 1)

    donde, params = [], []
    if prof.isdigit():
        donde.append("e.profesor_id = ?")
        params.append(int(prof))
    if sem:
        donde.append("e.semestre = ?")
        params.append(sem)
    if car:
        donde.append("e.carrera = ?")
        params.append(car)
    clausula = ("WHERE " + " AND ".join(donde)) if donde else ""

    total = db.execute(f"SELECT COUNT(*) FROM evaluaciones e {clausula}",
                       params).fetchone()[0]
    filas = db.execute(f"""
        SELECT e.id, e.fecha, e.semestre, e.carrera, p.nombre
        FROM evaluaciones e JOIN profesores p ON p.id = e.profesor_id
        {clausula} ORDER BY e.id DESC LIMIT ? OFFSET ?
    """, params + [POR_PAGINA, (pagina - 1) * POR_PAGINA]).fetchall()

    lista_prof = db.execute("SELECT id, nombre, semestre, carrera FROM profesores "
                            "ORDER BY semestre, carrera, nombre").fetchall()
    paginas = max((total + POR_PAGINA - 1) // POR_PAGINA, 1)
    filtros = {"profesor": prof, "semestre": sem, "carrera": car}
    return render_template("admin/evaluaciones.html", filas=filas, total=total,
                           pagina=pagina, paginas=paginas, filtros=filtros,
                           lista_prof=lista_prof, carreras=_carreras,
                           todas=todas_las_carreras())


@admin.route("/evaluaciones/<int:eid>")
@login_required
def evaluacion(eid):
    ev = _get_db().execute("""
        SELECT e.*, p.nombre FROM evaluaciones e
        JOIN profesores p ON p.id = e.profesor_id WHERE e.id = ?
    """, (eid,)).fetchone()
    if ev is None:
        abort(404)
    respuestas = [(titulo, opciones.get(ev[campo], ev[campo]))
                  for campo, titulo, opciones in PREGUNTAS_INFO]
    comentarios = [(titulo, ev[campo]) for campo, titulo in ABIERTAS_INFO]
    return render_template("admin/evaluacion.html", ev=ev,
                           respuestas=respuestas, comentarios=comentarios)


@admin.route("/evaluaciones/<int:eid>/eliminar", methods=["POST"])
@login_required
def eliminar_evaluacion(eid):
    db = _get_db()
    db.execute("DELETE FROM evaluaciones WHERE id = ?", (eid,))
    db.commit()
    flash("Evaluación eliminada.", "ok")
    return redirect(url_for("admin.evaluaciones"))


@admin.route("/evaluaciones/vaciar", methods=["POST"])
@login_required
def vaciar_evaluaciones():
    if request.form.get("confirmacion", "").strip() != "BORRAR":
        flash('Para vaciar todo debes escribir BORRAR en mayúsculas.', "error")
        return redirect(url_for("admin.evaluaciones"))
    db = _get_db()
    db.execute("DELETE FROM evaluaciones")
    db.execute("DELETE FROM participaciones")
    db.commit()
    flash("Se eliminaron todas las evaluaciones.", "ok")
    return redirect(url_for("admin.evaluaciones"))


# ---------- Exportar y respaldo ----------
def limpiar(valor):
    # Evita que Excel interprete un comentario como fórmula
    if isinstance(valor, str) and valor.startswith(("=", "+", "-", "@")):
        return "'" + valor
    return valor


@admin.route("/exportar.csv")
@login_required
def exportar():
    campos = [c for c, _, _ in PREGUNTAS_INFO] + [c for c, _ in ABIERTAS_INFO]
    columnas = ", ".join("e." + c for c in campos)
    filas = _get_db().execute(f"""
        SELECT e.id, e.fecha, p.nombre AS profesor, e.semestre, e.carrera, {columnas}
        FROM evaluaciones e JOIN profesores p ON p.id = e.profesor_id
        ORDER BY e.id
    """).fetchall()

    salida = io.StringIO()
    escritor = csv.writer(salida)
    cabecera = ["id", "fecha", "profesor", "semestre", "carrera"] + campos
    escritor.writerow(cabecera)
    for f in filas:
        escritor.writerow([limpiar(f[c]) for c in cabecera])

    return Response("\ufeff" + salida.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition":
                             "attachment; filename=evaluaciones.csv"})


@admin.route("/respaldo")
@login_required
def respaldo():
    if not os.path.exists(_db_path):
        flash("El respaldo de archivo solo existe en SQLite. "
              "En producción usa el CSV y los respaldos de PostgreSQL.", "error")
        return redirect(url_for("admin.panel"))

    nombre = "respaldo_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".db"
    return send_file(_db_path, as_attachment=True, download_name=nombre)