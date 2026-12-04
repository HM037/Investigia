# Motor de búsqueda
# -----------------
# Consulta varias fuentes AL MISMO TIEMPO y junta sus resultados.
# Regla importante del proyecto: si una fuente falla, las demás siguen.
# Por eso cada fuente se consulta por separado y sus errores se guardan
# en vez de detener toda la búsqueda.

from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest

from app.connectors import crossref, eric, openalex, pubmed, semantic_scholar
from app.connectors.base import ErrorDeConector
from app.services.deduplication import quitar_duplicados

# Fuentes disponibles: clave que llega en la dirección -> (nombre, módulo).
# El orden importa: si un trabajo se repite, se queda el de la primera fuente.
FUENTES = {
    "openalex": ("OpenAlex", openalex),
    "crossref": ("Crossref", crossref),
    "eric": ("ERIC", eric),
    "pubmed": ("PubMed", pubmed),
    "semanticscholar": ("Semantic Scholar", semantic_scholar),
}

# Ninguna fuente nos deja pasar de cierta cantidad de páginas.
MAXIMO_PAGINAS = 50


def consultar_una(clave, texto, por_pagina, pagina):
    """Consulta una fuente y devuelve sus datos o su error, sin detener nada."""
    nombre, modulo = FUENTES[clave]
    try:
        datos = modulo.buscar(texto, por_pagina=por_pagina, pagina=pagina)
        return {"clave": clave, "nombre": nombre, "total": datos["total"],
                "error": None, "resultados": datos["resultados"]}
    except ErrorDeConector as error:
        mensaje = str(error)
    except Exception:
        # Un error que no esperábamos (por ejemplo, la fuente cambió su formato).
        mensaje = f"{nombre} devolvió datos que no pudimos leer."
    return {"clave": clave, "nombre": nombre, "total": 0, "error": mensaje, "resultados": []}


def intercalar(listas):
    """Mezcla las listas tomando uno de cada fuente por turno:
    OpenAlex 1, Crossref 1, ERIC 1, OpenAlex 2, Crossref 2..."""
    mezclados = []
    for grupo in zip_longest(*listas):
        mezclados.extend(r for r in grupo if r is not None)
    return mezclados


def buscar(texto, claves, por_pagina=10, pagina=1):
    """Busca en las fuentes pedidas y devuelve resultados unificados."""
    # Cada fuente se consulta en su propio hilo, así esperamos a la más lenta
    # y no a la suma de todas.
    with ThreadPoolExecutor(max_workers=len(claves)) as ejecutor:
        tareas = [ejecutor.submit(consultar_una, c, texto, por_pagina, pagina) for c in claves]
        respuestas = [t.result() for t in tareas]

    resultados = quitar_duplicados(intercalar([r["resultados"] for r in respuestas]))

    # Mostramos las fuentes de cada trabajo siempre en el mismo orden.
    orden = [nombre for nombre, _ in FUENTES.values()]
    for resultado in resultados:
        resultado["fuentes"].sort(key=orden.index)

    # Calculamos las páginas con la fuente que más resultados tenga.
    mayor_total = max(r["total"] for r in respuestas)
    paginas = min(MAXIMO_PAGINAS, -(-mayor_total // por_pagina))  # división hacia arriba

    return {
        "consulta": texto,
        "pagina": pagina,
        "paginas": paginas,
        "fuentes": [
            {"clave": r["clave"], "nombre": r["nombre"], "total": r["total"], "error": r["error"]}
            for r in respuestas
        ],
        "resultados": resultados,
    }
