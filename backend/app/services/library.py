# Biblioteca personal
# -------------------
# Guardar, consultar y organizar en colecciones las investigaciones.
# Aquí está toda la lógica; las rutas de la API solo llaman a estas funciones.
#
# Cada persona tiene su propia biblioteca: TODAS las consultas filtran por
# usuario_id, para que nadie pueda ver ni cambiar lo que guardó otra persona.

import json
import sqlite3

from app.database.conexion import abrir
from app.services import apa
from app.services.deduplication import clave_de


class NoEncontrado(Exception):
    pass


class YaExiste(Exception):
    pass


# ---------- Investigaciones ----------

def guardar(usuario_id, datos):
    """Guarda una investigación. Si ya estaba guardada, no la repite.
    Devuelve (id, es_nueva)."""
    clave = clave_de(datos)
    with abrir() as base:
        fila = base.execute("SELECT id FROM investigaciones WHERE usuario_id = ? AND clave = ?",
                            (usuario_id, clave)).fetchone()
        if fila:
            return fila["id"], False
        cursor = base.execute(
            "INSERT INTO investigaciones (usuario_id, clave, titulo, anio, doi, datos) VALUES (?, ?, ?, ?, ?, ?)",
            (usuario_id, clave, datos["titulo"], datos.get("anio"), datos.get("doi"),
             json.dumps(datos, ensure_ascii=False)),
        )
        return cursor.lastrowid, True


def convertir(fila, colecciones):
    """Une los datos guardados con su id, fecha, colecciones y referencia APA."""
    datos = json.loads(fila["datos"])
    datos["id"] = fila["id"]
    datos["guardada_en"] = fila["guardada_en"]
    datos["colecciones"] = colecciones.get(fila["id"], [])
    datos["referencia_apa"] = apa.referencia(datos)
    return datos


def existe_coleccion(base, usuario_id, coleccion_id):
    return base.execute("SELECT 1 FROM colecciones WHERE id = ? AND usuario_id = ?",
                        (coleccion_id, usuario_id)).fetchone() is not None


def listar(usuario_id, coleccion_id=None):
    """Devuelve las investigaciones guardadas, de la más reciente a la más antigua.
    Si se indica una colección, solo las de esa colección."""
    with abrir() as base:
        if coleccion_id is None:
            filas = base.execute("SELECT * FROM investigaciones WHERE usuario_id = ? ORDER BY id DESC",
                                 (usuario_id,)).fetchall()
        else:
            if not existe_coleccion(base, usuario_id, coleccion_id):
                raise NoEncontrado("Esa colección no existe.")
            filas = base.execute(
                """SELECT i.* FROM investigaciones i
                   JOIN coleccion_documentos cd ON cd.investigacion_id = i.id
                   WHERE cd.coleccion_id = ? AND i.usuario_id = ? ORDER BY i.id DESC""",
                (coleccion_id, usuario_id),
            ).fetchall()

        # Para cada investigación, la lista de colecciones donde está.
        colecciones = {}
        for rel in base.execute(
            """SELECT cd.* FROM coleccion_documentos cd
               JOIN colecciones c ON c.id = cd.coleccion_id WHERE c.usuario_id = ?""", (usuario_id,)
        ):
            colecciones.setdefault(rel["investigacion_id"], []).append(rel["coleccion_id"])

    return [convertir(f, colecciones) for f in filas]


def obtener_varias(usuario_id, ids):
    """Devuelve las investigaciones pedidas, en el mismo orden en que se pidieron."""
    if not ids:
        return []
    marcas = ",".join("?" * len(ids))
    with abrir() as base:
        filas = base.execute(f"SELECT * FROM investigaciones WHERE usuario_id = ? AND id IN ({marcas})",
                             [usuario_id, *ids]).fetchall()
    por_id = {f["id"]: convertir(f, {}) for f in filas}
    if any(i not in por_id for i in ids):
        raise NoEncontrado("Alguna de las investigaciones elegidas ya no está en tu biblioteca.")
    return [por_id[i] for i in ids]


def quitar(usuario_id, investigacion_id):
    with abrir() as base:
        cursor = base.execute("DELETE FROM investigaciones WHERE id = ? AND usuario_id = ?",
                              (investigacion_id, usuario_id))
        if cursor.rowcount == 0:
            raise NoEncontrado("Esa investigación no está en tu biblioteca.")


def ids_por_clave(usuario_id, resultados):
    """Para los resultados de una búsqueda, dice cuáles ya están guardados.
    Devuelve {clave: id}."""
    claves = [clave_de(r) for r in resultados]
    if not claves or usuario_id is None:
        return {}
    marcas = ",".join("?" * len(claves))
    with abrir() as base:
        filas = base.execute(
            f"SELECT id, clave FROM investigaciones WHERE usuario_id = ? AND clave IN ({marcas})",
            [usuario_id, *claves],
        ).fetchall()
    return {f["clave"]: f["id"] for f in filas}


# ---------- Análisis de la IA ----------

def guardar_analisis(usuario_id, tarea, indicacion, documentos, resultado):
    copia = [{"id": d["id"], "titulo": d["titulo"], "referencia_apa": d["referencia_apa"]} for d in documentos]
    with abrir() as base:
        cursor = base.execute(
            """INSERT INTO analisis_ia (usuario_id, tarea, indicacion, documentos, resultado, proveedor, modelo)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (usuario_id, tarea, indicacion, json.dumps(copia, ensure_ascii=False),
             json.dumps(resultado, ensure_ascii=False), resultado["proveedor"], resultado["modelo"]),
        )
        return cursor.lastrowid


def leer_analisis(fila):
    return {"id": fila["id"], "tarea": fila["tarea"], "indicacion": fila["indicacion"],
            "creado_en": fila["creado_en"], "documentos": json.loads(fila["documentos"]),
            "resultado": json.loads(fila["resultado"])}


def obtener_analisis(usuario_id, analisis_id):
    with abrir() as base:
        fila = base.execute("SELECT * FROM analisis_ia WHERE id = ? AND usuario_id = ?",
                            (analisis_id, usuario_id)).fetchone()
    if not fila:
        raise NoEncontrado("Ese análisis no existe.")
    return leer_analisis(fila)


def listar_analisis(usuario_id, limite=20):
    with abrir() as base:
        filas = base.execute("SELECT * FROM analisis_ia WHERE usuario_id = ? ORDER BY id DESC LIMIT ?",
                             (usuario_id, limite)).fetchall()
    return [leer_analisis(f) for f in filas]


def borrar_analisis(usuario_id, analisis_id):
    with abrir() as base:
        if base.execute("DELETE FROM analisis_ia WHERE id = ? AND usuario_id = ?",
                        (analisis_id, usuario_id)).rowcount == 0:
            raise NoEncontrado("Ese análisis no existe.")


# ---------- Colecciones ----------

def listar_colecciones(usuario_id):
    with abrir() as base:
        filas = base.execute(
            """SELECT c.id, c.nombre, COUNT(cd.investigacion_id) AS cantidad
               FROM colecciones c
               LEFT JOIN coleccion_documentos cd ON cd.coleccion_id = c.id
               WHERE c.usuario_id = ?
               GROUP BY c.id ORDER BY c.nombre COLLATE NOCASE""", (usuario_id,)
        ).fetchall()
    return [dict(f) for f in filas]


def crear_coleccion(usuario_id, nombre):
    try:
        with abrir() as base:
            cursor = base.execute("INSERT INTO colecciones (usuario_id, nombre) VALUES (?, ?)",
                                  (usuario_id, nombre))
            return {"id": cursor.lastrowid, "nombre": nombre, "cantidad": 0}
    except sqlite3.IntegrityError:
        # UNIQUE impide que una persona tenga dos colecciones con el mismo nombre.
        raise YaExiste(f"Ya tienes una colección llamada «{nombre}».")


def borrar_coleccion(usuario_id, coleccion_id):
    """Borra la colección. Las investigaciones siguen en la biblioteca."""
    with abrir() as base:
        cursor = base.execute("DELETE FROM colecciones WHERE id = ? AND usuario_id = ?",
                              (coleccion_id, usuario_id))
        if cursor.rowcount == 0:
            raise NoEncontrado("Esa colección no existe.")


def asignar_colecciones(usuario_id, investigacion_id, colecciones_ids):
    """Deja la investigación exactamente en las colecciones indicadas."""
    with abrir() as base:
        if not base.execute("SELECT 1 FROM investigaciones WHERE id = ? AND usuario_id = ?",
                            (investigacion_id, usuario_id)).fetchone():
            raise NoEncontrado("Esa investigación no está en tu biblioteca.")
        propias = {f["id"] for f in base.execute("SELECT id FROM colecciones WHERE usuario_id = ?",
                                                 (usuario_id,))}
        if set(colecciones_ids) - propias:
            raise NoEncontrado("Alguna de las colecciones elegidas ya no existe.")
        base.execute("DELETE FROM coleccion_documentos WHERE investigacion_id = ?", (investigacion_id,))
        base.executemany(
            "INSERT INTO coleccion_documentos (coleccion_id, investigacion_id) VALUES (?, ?)",
            [(c, investigacion_id) for c in set(colecciones_ids)],
        )
