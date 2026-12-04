# Conector con Semantic Scholar
# -----------------------------
# Semantic Scholar es un buscador académico del Instituto Allen de
# Inteligencia Artificial. Cubre todas las áreas.
#
# Importante: sin clave, todas las personas del mundo comparten el mismo
# límite de consultas, y muchas veces está saturado (error 429).
# Con una clave gratuita funciona mucho mejor. La clave va en el archivo .env.

import os

import httpx

from app.connectors.base import ErrorDeConector

URL_SEMANTIC = "https://api.semanticscholar.org/graph/v1/paper/search"

CAMPOS = "title,authors,year,venue,externalIds,url,abstract,citationCount,isOpenAccess,openAccessPdf"

TIEMPO_ESPERA = 15

# Semantic Scholar no deja pasar del resultado número 1000 en esta búsqueda.
LIMITE_RESULTADOS = 1000


def normalizar(trabajo):
    """Convierte un resultado de Semantic Scholar al formato común de InvestigIA."""
    ids = trabajo.get("externalIds") or {}
    doi = ids.get("DOI")
    pdf = (trabajo.get("openAccessPdf") or {}).get("url") or None

    autores = []
    for autor in trabajo.get("authors") or []:
        if autor.get("name"):
            autores.append(autor["name"])

    acceso = trabajo.get("isOpenAccess")

    return {
        "fuente": "Semantic Scholar",
        "id_fuente": trabajo.get("paperId"),
        "titulo": trabajo.get("title") or "Sin título",
        "autores": autores,
        "anio": trabajo.get("year"),
        "revista": trabajo.get("venue") or None,
        "idioma": None,
        "doi": f"https://doi.org/{doi}" if doi else None,
        "enlace": trabajo.get("url"),
        "acceso_abierto": acceso if isinstance(acceso, bool) else None,
        "enlace_texto_completo": pdf,
        "citas": trabajo.get("citationCount"),
        "revisado_por_pares": None,
        "autores_detalle": None,
        "tipo": "articulo" if trabajo.get("venue") else "documento",
        "volumen": None,
        "numero": None,
        "paginas": None,
        "resumen": trabajo.get("abstract"),
    }


def buscar(texto, por_pagina=10, pagina=1):
    """Busca trabajos en Semantic Scholar y devuelve el total y la lista de resultados."""
    desde = (pagina - 1) * por_pagina
    if desde + por_pagina > LIMITE_RESULTADOS:
        return {"total": LIMITE_RESULTADOS, "pagina": pagina, "resultados": []}

    parametros = {"query": texto, "limit": por_pagina, "offset": desde, "fields": CAMPOS}
    encabezados = {}
    clave = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
    if clave:
        encabezados["x-api-key"] = clave

    try:
        respuesta = httpx.get(URL_SEMANTIC, params=parametros, headers=encabezados,
                              timeout=TIEMPO_ESPERA)
    except httpx.TimeoutException:
        raise ErrorDeConector("Semantic Scholar tardó demasiado en responder.")
    except httpx.HTTPError:
        raise ErrorDeConector("No se pudo conectar con Semantic Scholar.")

    if respuesta.status_code == 429:
        if clave:
            raise ErrorDeConector("Semantic Scholar recibió demasiadas consultas. Espera un momento.")
        raise ErrorDeConector(
            "Semantic Scholar está saturado y no atiende consultas sin clave en este momento. "
            "Con una clave gratuita en el archivo .env funciona mejor."
        )
    if respuesta.status_code != 200:
        raise ErrorDeConector(
            f"Semantic Scholar respondió con un error (código {respuesta.status_code})."
        )

    datos = respuesta.json()
    resultados = [normalizar(t) for t in datos.get("data") or []]
    total = min(datos.get("total") or 0, LIMITE_RESULTADOS)
    return {"total": total, "pagina": pagina, "resultados": resultados}
