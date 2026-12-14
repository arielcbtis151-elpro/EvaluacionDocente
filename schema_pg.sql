CREATE TABLE IF NOT EXISTS profesores (
  id SERIAL PRIMARY KEY,
  nombre TEXT NOT NULL,
  semestre TEXT NOT NULL,
  carrera TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evaluaciones (
  id SERIAL PRIMARY KEY,
  profesor_id INTEGER NOT NULL REFERENCES profesores(id),
  semestre TEXT NOT NULL,
  carrera TEXT NOT NULL,
  puntualidad TEXT NOT NULL,
  dominar TEXT NOT NULL,
  part TEXT NOT NULL,
  respeto TEXT NOT NULL,
  temas TEXT NOT NULL,
  dudas TEXT NOT NULL,
  orden TEXT NOT NULL,
  cal TEXT NOT NULL,
  evaluacion TEXT NOT NULL,
  ap TEXT NOT NULL,
  pa1 TEXT NOT NULL,
  pa2 TEXT NOT NULL,
  pa3 TEXT NOT NULL,
  pa4 TEXT NOT NULL,
  pa5 TEXT NOT NULL,
  fecha TEXT
);

CREATE TABLE IF NOT EXISTS participaciones (
  huella TEXT NOT NULL,
  profesor_id INTEGER NOT NULL,
  PRIMARY KEY (huella, profesor_id)
);