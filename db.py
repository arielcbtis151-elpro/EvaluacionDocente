import os
import sqlite3

from flask import g

import config

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "evaluaciones.db")   # solo SQLite (local)
USAR_PG = bool(config.DATABASE_URL)

if USAR_PG:
    import psycopg
    ErrorIntegridad = psycopg.IntegrityError
    SCHEMA = os.path.join(BASE_DIR, "schema_pg.sql")
else:
    ErrorIntegridad = sqlite3.IntegrityError
    SCHEMA = os.path.join(BASE_DIR, "schema.sql")


class Fila(tuple):
    """Fila que se puede leer por posición o por nombre de columna."""

    def __new__(cls, columnas, valores):
        obj = super().__new__(cls, valores)
        obj._columnas = list(columnas)
        return obj

    def __getitem__(self, clave):
        if isinstance(clave, str):
            return tuple.__getitem__(self, self._columnas.index(clave))
        return tuple.__getitem__(self, clave)

    def keys(self):
        return list(self._columnas)


def _fabrica_filas(cursor):
    columnas = [c.name for c in (cursor.description or [])]
    return lambda valores: Fila(columnas, valores)


class ConexionPG:
    """Hace que psycopg se use igual que sqlite3 en el resto del código."""

    def __init__(self, url):
        self.conn = psycopg.connect(url, row_factory=_fabrica_filas)

    def execute(self, sql, params=()):
        return self.conn.execute(sql.replace("?", "%s"), params)

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        self.conn.close()


def get_db():
    if "db" not in g:
        if USAR_PG:
            g.db = ConexionPG(config.DATABASE_URL)
        else:
            g.db = sqlite3.connect(DATABASE)
            g.db.row_factory = sqlite3.Row
    return g.db


def cerrar_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with open(SCHEMA, encoding="utf-8") as f:
        script = f.read()
    if USAR_PG:
        with psycopg.connect(config.DATABASE_URL) as conn:
            conn.execute(script)
    else:
        with sqlite3.connect(DATABASE) as db:
            db.executescript(script)