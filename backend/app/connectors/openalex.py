# Conector con OpenAlex
# ---------------------
# Este archivo se encarga de UNA sola cosa: hablar con la API de OpenAlex
# y devolver los resultados en un formato sencillo y siempre igual.
# Si OpenAlex falla, este conector avisa con un mensaje claro en español,
# pero no detiene el resto de la plataforma.

import os

import httpx

from app.connectors.base import ErrorDeConector

URL_OPENALEX = "https://api.openalex.org/works"

# Pedimos solo los campos que usamos. Así la respuesta es más pequeña y rápida.
CAMPOS = (
    "id,doi,display_name,publication_year,language,authorships,"
    "primary_location,open_access,cited_by_count,abstract_inverted_index,type,biblio"
)

# Segundos máximos que esperamos a OpenAlex antes de rendirnos.
TIEMPO_ESPERA = 15


def reconstruir_resumen(indice):
    """OpenAlex no entrega el resumen como texto, sino como un índice:
    cada palabra con las posiciones donde aparece. Aquí lo volvemos a armar."""
    if not indice:
        return None
    posiciones = {}
    for palabra, lugares in indice.items():
        for lugar in lugares:
            posiciones[lugar] = palabra
    return " ".join(posiciones[i] for i in sorted(posiciones))


def normalizar(trabajo):
    """Convierte un resultado de OpenAlex en un diccionario sencillo.
    Usamos .get() y 'or {}' porque cualquier campo puede venir vacío."""
    ubicacion = trabajo.get("primary_location") or {}
    revista = (ubicacion.get("source") or {}).get("display_name")
    acceso = trabajo.get("open_access") or {}

    autores = []
    for autoria in trabajo.get("authorships") or []:
        nombre = (autoria.get("author") or {}).get("display_name")
        if nombre:
            autores.append(nombre)

    biblio = trabajo.get("biblio") or {}
    primera, ultima = biblio.get("first_page"), biblio.get("last_page")
    paginas = f"{primera}-{ultima}" if primera and ultima and primera != ultima else primera

    return {
        "fuente": "OpenAlex",
        "id_fuente": trabajo.get("id"),
        "titulo": trabajo.get("display_name") or "Sin título",
        "autores": autores,
        "anio": trabajo.get("publication_year"),
        "revista": revista,
        "idioma": trabajo.get("language"),
        "doi": trabajo.get("doi"),
        "enlace": ubicacion.get("landing_page_url") or trabajo.get("doi") or trabajo.get("id"),
        "acceso_abierto": bool(acceso.get("is_oa")),
        "enlace_texto_completo": acceso.get("oa_url"),
        "citas": trabajo.get("cited_by_count") or 0,
        "revisado_por_pares": None,
        # Datos para la referencia APA. OpenAlex no separa apellido y nombre:
        # lo dejamos en None para que otra fuente (Crossref, PubMed) lo complete.
        "autores_detalle": None,
        "tipo": "articulo" if revista and trabajo.get("type") in ("article", "review") else "documento",
        "volumen": biblio.get("volume"),
        "numero": biblio.get("issue"),
        "paginas": paginas,
        "resumen": reconstruir_resumen(trabajo.get("abstract_inverted_index")),
    }


def buscar(texto, por_pagina=10, pagina=1):
    """Busca trabajos en OpenAlex y devuelve el total y la lista de resultados."""
    parametros = {
        "search": texto,
        "per_page": por_pagina,
        "page": pagina,
        "select": CAMPOS,
    }
    # La clave se lee del archivo .env (nunca se escribe en el código).
    clave = os.getenv("OPENALEX_API_KEY")
    if clave:
        parametros["api_key"] = clave

    try:
        respuesta = httpx.get(URL_OPENALEX, params=parametros, timeout=TIEMPO_ESPERA)
    except httpx.TimeoutException:
        raise ErrorDeConector("OpenAlex tardó demasiado en responder. Intenta de nuevo.")
    except httpx.HTTPError:
        raise ErrorDeConector("No se pudo conectar con OpenAlex. Revisa tu conexión a internet.")

    if respuesta.status_code == 429:
        raise ErrorDeConector(
            "Se agotó el límite diario de consultas a OpenAlex. "
            "Agrega tu clave gratuita en el archivo .env o intenta mañana."
        )
    if respuesta.status_code != 200:
        raise ErrorDeConector(f"OpenAlex respondió con un error (código {respuesta.status_code}).")

    datos = respuesta.json()
    resultados = [normalizar(t) for t in datos.get("results") or []]
    total = (datos.get("meta") or {}).get("count") or 0
    return {"total": total, "pagina": pagina, "resultados": resultados}
