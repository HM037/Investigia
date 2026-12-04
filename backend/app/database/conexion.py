# Conexión con la base de datos
# -----------------------------
# Usamos SQLite: una base de datos que vive en un solo archivo
# (datos/investigia.db) y que viene incluida con Python.
# No hay que instalar ni administrar ningún servidor.
#
# La carpeta de datos se puede cambiar con la variable DATOS_DIR del archivo .env.
# En un servidor de internet debe apuntar a un disco que no se borre
# (por ejemplo, DATOS_DIR=/var/data en Render).

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

# backend/app/database/conexion.py -> subimos tres niveles hasta "backend".
CARPETA_BACKEND = Path(__file__).resolve().parent.parent.parent
CARPETA_DATOS = Path(os.getenv("DATOS_DIR") or CARPETA_BACKEND / "datos")
RUTA_BASE = CARPETA_DATOS / "investigia.db"

# Las tablas, escritas en SQL (el idioma de las bases de datos).
# "IF NOT EXISTS" significa: créala solo si todavía no existe.
ESQUEMA = """
-- Personas usuarias. La contraseña nunca se guarda: solo una "huella" (hash).
CREATE TABLE IF NOT EXISTS usuarios (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    correo      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nombre      TEXT NOT NULL,
    clave_hash  TEXT NOT NULL,
    creado_en   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Sesiones abiertas: cada vez que alguien entra se crea una.
-- Guardamos la huella del código de la sesión, no el código mismo.
CREATE TABLE IF NOT EXISTS sesiones (
    token_hash  TEXT PRIMARY KEY,
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    expira_en   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS investigaciones (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id  INTEGER REFERENCES usuarios(id) ON DELETE CASCADE,
    clave       TEXT NOT NULL,          -- huella para no guardar dos veces lo mismo
    titulo      TEXT NOT NULL,
    anio        INTEGER,
    doi         TEXT,
    datos       TEXT NOT NULL,          -- todos los datos del trabajo, en formato JSON
    guardada_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (usuario_id, clave)          -- cada persona guarda cada trabajo una sola vez
);

CREATE TABLE IF NOT EXISTS colecciones (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id  INTEGER REFERENCES usuarios(id) ON DELETE CASCADE,
    nombre      TEXT NOT NULL COLLATE NOCASE,   -- no distingue mayúsculas
    creada_en   TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (usuario_id, nombre)
);

-- Relación entre colecciones e investigaciones.
-- Una investigación puede estar en varias colecciones.
CREATE TABLE IF NOT EXISTS coleccion_documentos (
    coleccion_id     INTEGER NOT NULL REFERENCES colecciones(id) ON DELETE CASCADE,
    investigacion_id INTEGER NOT NULL REFERENCES investigaciones(id) ON DELETE CASCADE,
    PRIMARY KEY (coleccion_id, investigacion_id)
);

-- Análisis hechos por el asistente de IA. Guardamos una copia de los
-- documentos analizados, por si después se quitan de la biblioteca.
CREATE TABLE IF NOT EXISTS analisis_ia (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id  INTEGER REFERENCES usuarios(id) ON DELETE CASCADE,
    tarea       TEXT NOT NULL,
    indicacion  TEXT,
    documentos  TEXT NOT NULL,   -- JSON: título y referencia APA de cada documento
    resultado   TEXT NOT NULL,   -- JSON: lo que respondió la IA, ya comprobado
    proveedor   TEXT NOT NULL,
    modelo      TEXT NOT NULL,
    creado_en   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


@contextmanager
def abrir():
    """Abre la base de datos, la entrega para usarla y la cierra al terminar.
    Si todo salió bien, guarda los cambios (commit)."""
    CARPETA_DATOS.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(RUTA_BASE)
    conexion.row_factory = sqlite3.Row  # permite leer columnas por su nombre
    conexion.execute("PRAGMA foreign_keys = ON")  # activa el borrado en cascada
    try:
        yield conexion
        conexion.commit()
    finally:
        conexion.close()


def columnas(conexion, tabla):
    return {fila["name"] for fila in conexion.execute(f"PRAGMA table_info({tabla})")}


def migrar_a_usuarios(conexion):
    """La versión 0.7 no tenía cuentas. Si encontramos tablas de esa versión,
    las rehacemos con la columna usuario_id y copiamos los datos.
    Los datos copiados quedan sin dueño (usuario_id vacío) hasta que se crea
    la primera cuenta, que se queda con ellos."""
    viejas = ["investigaciones", "colecciones", "coleccion_documentos", "analisis_ia"]
    existentes = [t for t in viejas if columnas(conexion, t)]
    if not existentes or "usuario_id" in columnas(conexion, "investigaciones"):
        return  # base nueva o ya migrada
    conexion.commit()
    conexion.execute("PRAGMA foreign_keys = OFF")
    conexion.execute("PRAGMA legacy_alter_table = ON")
    for tabla in existentes:
        conexion.execute(f"ALTER TABLE {tabla} RENAME TO {tabla}_v1")
    conexion.executescript(ESQUEMA)
    if "investigaciones" in existentes:
        conexion.execute("""INSERT INTO investigaciones (id, clave, titulo, anio, doi, datos, guardada_en)
                            SELECT id, clave, titulo, anio, doi, datos, guardada_en FROM investigaciones_v1""")
    if "colecciones" in existentes:
        conexion.execute("""INSERT INTO colecciones (id, nombre, creada_en)
                            SELECT id, nombre, creada_en FROM colecciones_v1""")
    if "coleccion_documentos" in existentes:
        conexion.execute("""INSERT INTO coleccion_documentos (coleccion_id, investigacion_id)
                            SELECT coleccion_id, investigacion_id FROM coleccion_documentos_v1""")
    if "analisis_ia" in existentes:
        conexion.execute("""INSERT INTO analisis_ia (id, tarea, indicacion, documentos, resultado,
                                                     proveedor, modelo, creado_en)
                            SELECT id, tarea, indicacion, documentos, resultado, proveedor, modelo, creado_en
                            FROM analisis_ia_v1""")
    for tabla in existentes:
        conexion.execute(f"DROP TABLE {tabla}_v1")
    conexion.commit()
    conexion.execute("PRAGMA legacy_alter_table = OFF")
    conexion.execute("PRAGMA foreign_keys = ON")


def crear_tablas():
    with abrir() as conexion:
        migrar_a_usuarios(conexion)
        conexion.executescript(ESQUEMA)
