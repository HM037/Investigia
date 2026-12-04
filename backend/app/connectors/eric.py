# Conector con ERIC
# -----------------
# ERIC es la base de datos de investigación educativa del Instituto de
# Ciencias de la Educación de Estados Unidos (IES). Es gratuita y no pide clave.
# ERIC no entrega DOI ni número de citas, pero sí indica si el trabajo fue
# revisado por pares y si ERIC tiene el texto completo gratis.

import httpx

from app.connectors.base import ErrorDeConector

URL_ERIC = "https://api.ies.ed.gov/eric/"

CAMPOS = (
    "id,title,author,description,publicationdateyear,source,"
    "language,peerreviewed,e_fulltextauth"
)

TIEMPO_ESPERA = 15

# ERIC escribe el idioma con su nombre en inglés. Lo pasamos al código de dos letras.
IDIOMAS = {
    "English": "en",
    "Spanish": "es",
    "French": "fr",
    "Portuguese": "pt",
    "German": "de",
    "Italian": "it",
}


def normalizar(trabajo):
    """Convierte un resultado de ERIC al formato común de InvestigIA."""
    identificador = trabajo.get("id")  # Por ejemplo: EJ526007 o ED496069
    idiomas = trabajo.get("language") or []

    # e_fulltextauth = 1 significa que ERIC tiene el texto completo gratis.
    tiene_texto = trabajo.get("e_fulltextauth") == 1
    texto_completo = (
        f"https://files.eric.ed.gov/fulltext/{identificador}.pdf"
        if tiene_texto and identificador
        else None
    )

    revisado = trabajo.get("peerreviewed")

    # ERIC escribe los autores como "Apellido, Nombre". A veces agrega
    # un rol al final, como ", Comp." (compilador), que no forma parte del nombre.
    detalle = []
    for autor in trabajo.get("author") or []:
        partes = [p.strip() for p in autor.split(",")]
        detalle.append({"apellido": partes[0], "nombre": partes[1] if len(partes) > 1 else None})

    # Los números EJ son artículos de revista; los ED, otros documentos.
    es_articulo = (identificador or "").startswith("EJ")

    return {
        "fuente": "ERIC",
        "id_fuente": identificador,
        "titulo": trabajo.get("title") or "Sin título",
        "autores": trabajo.get("author") or [],
        "anio": trabajo.get("publicationdateyear"),
        "revista": trabajo.get("source"),
        "idioma": IDIOMAS.get(idiomas[0]) if idiomas else None,
        "doi": None,
        "enlace": f"https://eric.ed.gov/?id={identificador}" if identificador else None,
        # Si ERIC no tiene el texto, no sabemos si está libre en otro sitio: None.
        "acceso_abierto": True if tiene_texto else None,
        "enlace_texto_completo": texto_completo,
        "citas": None,
        "revisado_por_pares": {"T": True, "F": False}.get(revisado),
        "autores_detalle": detalle or None,
        "tipo": "articulo" if es_articulo else "documento",
        "volumen": None,
        "numero": None,
        "paginas": None,
        "resumen": trabajo.get("description"),
    }


def buscar(texto, por_pagina=10, pagina=1):
    """Busca trabajos en ERIC y devuelve el total y la lista de resultados."""
    parametros = {
        "search": texto,
        "format": "json",
        "rows": por_pagina,
        "start": (pagina - 1) * por_pagina,
        "fields": CAMPOS,
    }

    try:
        respuesta = httpx.get(URL_ERIC, params=parametros, timeout=TIEMPO_ESPERA)
    except httpx.TimeoutException:
        raise ErrorDeConector("ERIC tardó demasiado en responder.")
    except httpx.HTTPError:
        raise ErrorDeConector("No se pudo conectar con ERIC.")

    if respuesta.status_code != 200:
        raise ErrorDeConector(f"ERIC respondió con un error (código {respuesta.status_code}).")

    datos = respuesta.json().get("response") or {}
    resultados = [normalizar(t) for t in datos.get("docs") or []]
    total = datos.get("numFound") or 0
    return {"total": total, "pagina": pagina, "resultados": resultados}
