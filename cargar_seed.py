import os
import shutil
import sqlite3
import sys
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE_DIR, "evaluaciones.db")
SEED = os.path.join(BASE_DIR, "seed.sql")


def leer_seed():
    """Lee seed.sql en una base temporal y devuelve los profesores deseados."""
    mem = sqlite3.connect(":memory:")
    mem.execute("CREATE TABLE profesores (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "nombre TEXT, semestre TEXT, carrera TEXT)")
    with open(SEED, encoding="utf-8") as f:
        mem.executescript(f.read())
    filas = mem.execute("SELECT nombre, semestre, carrera FROM profesores").fetchall()
    mem.close()
    return set(filas)  # el set elimina repetidos del seed


def respaldar():
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    destino = os.path.join(BASE_DIR, f"respaldo_{marca}.db")
    shutil.copy2(DB, destino)
    print(f"Respaldo creado: {os.path.basename(destino)}")


def sincronizar():
    if not os.path.exists(DB):
        print("No existe evaluaciones.db. Ejecuta primero 'python app.py' una vez.")
        return

    deseados = leer_seed()
    respaldar()

    with sqlite3.connect(DB) as db:
        filas = db.execute(
            "SELECT id, nombre, semestre, carrera FROM profesores ORDER BY id"
        ).fetchall()

        def num_evaluaciones(pid):
            return db.execute(
                "SELECT COUNT(*) FROM evaluaciones WHERE profesor_id = ?", (pid,)
            ).fetchone()[0]

        existentes = set()
        eliminados = 0
        conservados = []

        for pid, nombre, semestre, carrera in filas:
            clave = (nombre, semestre, carrera)
            total = num_evaluaciones(pid)

            if clave not in deseados:
                # Ya no está en seed.sql
                if total == 0:
                    db.execute("DELETE FROM profesores WHERE id = ?", (pid,))
                    eliminados += 1
                else:
                    conservados.append((clave, total))
            elif clave in existentes and total == 0:
                # Fila duplicada sin evaluaciones
                db.execute("DELETE FROM profesores WHERE id = ?", (pid,))
                eliminados += 1
            else:
                existentes.add(clave)

        nuevos = sorted(deseados - existentes)
        db.executemany(
            "INSERT INTO profesores (nombre, semestre, carrera) VALUES (?, ?, ?)",
            nuevos,
        )

    print(f"Agregados: {len(nuevos)}")
    print(f"Eliminados (sin evaluaciones): {eliminados}")
    if conservados:
        print("\nConservados porque ya tienen evaluaciones (no están en seed.sql):")
        for (nombre, semestre, carrera), total in conservados:
            print(f"  - {nombre} | {semestre} | {carrera} ({total} evaluaciones)")


def renombrar(nombre_viejo, nombre_nuevo, semestre, carrera):
    """Cambia el nombre de un profesor conservando sus evaluaciones."""
    respaldar()
    with sqlite3.connect(DB) as db:
        cur = db.execute(
            "UPDATE profesores SET nombre = ? "
            "WHERE nombre = ? AND semestre = ? AND carrera = ?",
            (nombre_nuevo, nombre_viejo, semestre, carrera),
        )
    print(f"Profesores actualizados: {cur.rowcount}")
    print("Recuerda cambiar también el nombre en seed.sql.")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sincronizar()
    elif sys.argv[1] == "renombrar" and len(sys.argv) == 6:
        renombrar(*sys.argv[2:6])
    else:
        print("Uso:")
        print("  python cargar_seed.py")
        print('  python cargar_seed.py renombrar "Nombre viejo" "Nombre nuevo" 5to Programacion')