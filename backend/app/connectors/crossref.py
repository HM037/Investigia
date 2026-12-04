# Conector con Crossref
# ---------------------
# Crossref es el registro oficial de los DOI. Sus datos bibliográficos
# (título, autores, revista, año) vienen directamente de las editoriales.
# Crossref no informa si un trabajo es de acceso abierto ni su idioma,
# así que esos datos quedan vacíos (None) en lugar de inventarlos.

import html
import os
import re

import httpx

from app.connectors.base import ErrorDeConector

URL_CROSSREF = "https://api.crossref.org/works"

# Campos que pedimos. Crossref rechaza la consulta si pedimos uno que no existe.
CAMPOS = (
    "DOI,title,author,issued,container-title,URL,is-referenced-by-count,abstract,"
    "type,volume,issue,page"
)

TIEMPO_ESPERA = 15


def limpiar_resumen(texto):
    """Crossref entrega el resumen con etiquetas XML, por ejemplo <jats:p>.
    Aquí quitamos las etiquetas y dejamos solo el texto."""
    if not texto:
        return None
    sin_etiquetas = re.sub(r"<[^>]+>", " ", texto)
    sin_etiquetas = html.unescape(sin_etiquetas)
    # Juntamos los espacios repetidos en uno solo.
    limpio = " ".join(sin_etiquetas.split())
    # Quitamos el espacio que queda antes de un signo: "braille ." -> "braille."
    limpio = re.sub(r"\s+([.,;:)])", r"\1", limpio)
    # Muchos resúmenes empiezan con la palabra "Abstract": la quitamos.
    limpio = re.sub(r"^(Abstract|Resumen|Summary)[:.]?\s+", "", limpio, flags=re.IGNORECASE)
    return limpio or None


def nombre_autor(autor):
    """Une nombre y apellido. Algunos autores son instituciones y solo traen 'name'."""
    partes = [autor.get("given"), autor.get("family")]
    nombre = " ".join(p for p in partes if p)
    return nombre or autor.get("name")


def normalizar(trabajo):
    """Convierte un resultado de Crossref al formato común de InvestigIA."""
    titulos = trabajo.get("title") or []
    revistas = trabajo.get("container-title") or []
    fecha = (trabajo.get("issued") or {}).get("date-parts") or [[None]]
    doi = trabajo.get("DOI")
    enlace_doi = f"https://doi.org/{doi}" if doi else None

    autores = []
    detalle = []
    for autor in trabajo.get("author") or []:
        nombre = nombre_autor(autor)
        if nombre:
            autores.append(nombre)
            if autor.get("family"):
                detalle.append({"apellido": autor["family"], "nombre": autor.get("given")})
            else:
                # Autor institucional, por ejemplo "UNESCO": no tiene nombre de pila.
                detalle.append({"apellido": nombre, "nombre": None})

    return {
        "fuente": "Crossref",
        "id_fuente": enlace_doi,
        "titulo": titulos[0] if titulos else "Sin título",
        "autores": autores,
        "anio": fecha[0][0] if fecha and fecha[0] else None,
        "revista": revistas[0] if revistas else None,
        "idioma": None,
        "doi": enlace_doi,
        "enlace": trabajo.get("URL") or enlace_doi,
        "acceso_abierto": None,
        "enlace_texto_completo": None,
        "citas": trabajo.get("is-referenced-by-count"),
        "revisado_por_pares": None,
        "autores_detalle": detalle or None,
        "tipo": "articulo" if trabajo.get("type") == "journal-article" else "documento",
        "volumen": trabajo.get("volume"),
        "numero": trabajo.get("issue"),
        "paginas": trabajo.get("page"),
        "resumen": limpiar_resumen(trabajo.get("abstract")),
    }


def buscar(texto, por_pagina=10, pagina=1):
    """Busca trabajos en Crossref y devuelve el total y la lista de resultados."""
    parametros = {
        "query": texto,
        "rows": por_pagina,
        "offset": (pagina - 1) * por_pagina,
        "select": CAMPOS,
    }
    # Si hay un correo en el archivo .env, Crossref nos atiende más rápido
    # (lo llaman "polite pool"). Es opcional.
    correo = os.getenv("CROSSREF_MAILTO")
    if correo:
        parametros["mailto"] = correo

    try:
        respuesta = httpx.get(URL_CROSSREF, params=parametros, timeout=TIEMPO_ESPERA)
    except httpx.TimeoutException:
        raise ErrorDeConector("Crossref tardó demasiado en responder.")
    except httpx.HTTPError:
        raise ErrorDeConector("No se pudo conectar con Crossref.")

    if respuesta.status_code == 429:
        raise ErrorDeConector("Crossref recibió demasiadas consultas seguidas. Espera un momento.")
    if respuesta.status_code != 200:
        raise ErrorDeConector(f"Crossref respondió con un error (código {respuesta.status_code}).")

    mensaje = respuesta.json().get("message") or {}
    resultados = [normalizar(t) for t in mensaje.get("items") or []]
    total = mensaje.get("total-results") or 0
    return {"total": total, "pagina": pagina, "resultados": resultados}
