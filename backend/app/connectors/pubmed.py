# Conector con PubMed
# -------------------
# PubMed es la base de datos de ciencias de la salud de la Biblioteca
# Nacional de Medicina de Estados Unidos. Útil para temas como baja visión,
# rehabilitación visual u oftalmología.
#
# PubMed se consulta en DOS pasos:
#   1. "esearch" devuelve la lista de números (PMID) de los artículos encontrados.
#   2. "efetch" devuelve los datos completos de esos artículos, en formato XML.
#
# Sin clave, PubMed acepta hasta 3 consultas por segundo; con clave, 10.

import os
import xml.etree.ElementTree as ET

import httpx

from app.connectors.base import ErrorDeConector

URL_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
TIEMPO_ESPERA = 15

# PubMed escribe el idioma con tres letras. Lo pasamos a dos.
IDIOMAS = {"eng": "en", "spa": "es", "fre": "fr", "por": "pt", "ger": "de", "ita": "it"}


def parametros_comunes():
    parametros = {"db": "pubmed", "tool": "investigia"}
    clave = os.getenv("NCBI_API_KEY")
    if clave:
        parametros["api_key"] = clave
    return parametros


def pedir(programa, parametros):
    """Hace una consulta a PubMed y traduce los errores a mensajes claros."""
    try:
        respuesta = httpx.get(URL_BASE + programa, params=parametros, timeout=TIEMPO_ESPERA)
    except httpx.TimeoutException:
        raise ErrorDeConector("PubMed tardó demasiado en responder.")
    except httpx.HTTPError:
        raise ErrorDeConector("No se pudo conectar con PubMed.")
    if respuesta.status_code == 429:
        raise ErrorDeConector("PubMed recibió demasiadas consultas seguidas. Espera un momento.")
    if respuesta.status_code != 200:
        raise ErrorDeConector(f"PubMed respondió con un error (código {respuesta.status_code}).")
    return respuesta


def texto_de(elemento):
    """Devuelve todo el texto de un elemento XML, incluido el de sus partes internas
    (por ejemplo, palabras en cursiva dentro de un título)."""
    if elemento is None:
        return None
    texto = " ".join("".join(elemento.itertext()).split())
    return texto or None


def limpiar_titulo(titulo):
    """PubMed termina los títulos con punto, y pone entre corchetes los títulos
    traducidos al inglés. Quitamos ambas cosas."""
    if not titulo:
        return "Sin título"
    titulo = titulo.rstrip(".")
    if titulo.startswith("[") and titulo.endswith("]"):
        titulo = titulo[1:-1]
    return titulo


def anio_de(articulo):
    """El año puede venir en <Year> o en <MedlineDate>, por ejemplo '2019 Jan-Feb'."""
    fecha = articulo.find("MedlineCitation/Article/Journal/JournalIssue/PubDate")
    if fecha is None:
        return None
    anio = fecha.findtext("Year") or (fecha.findtext("MedlineDate") or "")[:4]
    return int(anio) if anio.isdigit() else None


def normalizar(articulo):
    """Convierte un <PubmedArticle> del XML al formato común de InvestigIA."""
    pmid = articulo.findtext("MedlineCitation/PMID")
    datos = articulo.find("MedlineCitation/Article")

    autores = []
    detalle = []
    for autor in datos.findall("AuthorList/Author"):
        apellido, nombre_pila = autor.findtext("LastName"), autor.findtext("ForeName")
        nombre = " ".join(p for p in [nombre_pila, apellido] if p)
        if nombre:
            autores.append(nombre)
            detalle.append({"apellido": apellido, "nombre": nombre_pila})
        elif autor.findtext("CollectiveName"):
            # Autor institucional, por ejemplo un grupo de investigación.
            grupo = autor.findtext("CollectiveName")
            autores.append(grupo)
            detalle.append({"apellido": grupo, "nombre": None})

    # El resumen puede venir en partes: Objetivo, Métodos, Resultados...
    partes = []
    for parte in datos.findall("Abstract/AbstractText"):
        texto = texto_de(parte)
        if texto:
            etiqueta = parte.get("Label")
            partes.append(f"{etiqueta.capitalize()}: {texto}" if etiqueta else texto)

    # Identificadores: DOI y, si es de acceso abierto, el número PMC.
    ids = {i.get("IdType"): i.text for i in articulo.findall("PubmedData/ArticleIdList/ArticleId")}
    doi = ids.get("doi")
    pmc = ids.get("pmc")

    idioma = datos.findtext("Language")

    return {
        "fuente": "PubMed",
        "id_fuente": pmid,
        "titulo": limpiar_titulo(texto_de(datos.find("ArticleTitle"))),
        "autores": autores,
        "anio": anio_de(articulo),
        "revista": datos.findtext("Journal/Title"),
        "idioma": IDIOMAS.get(idioma),
        "doi": f"https://doi.org/{doi}" if doi else None,
        "enlace": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None,
        # Los artículos en PubMed Central (PMC) se pueden leer gratis.
        "acceso_abierto": True if pmc else None,
        "enlace_texto_completo": f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc}/" if pmc else None,
        "citas": None,
        "revisado_por_pares": None,
        "autores_detalle": detalle or None,
        "tipo": "articulo",
        "volumen": datos.findtext("Journal/JournalIssue/Volume"),
        "numero": datos.findtext("Journal/JournalIssue/Issue"),
        "paginas": datos.findtext("Pagination/MedlinePgn"),
        "resumen": " ".join(partes) or None,
    }


def buscar(texto, por_pagina=10, pagina=1):
    """Busca artículos en PubMed y devuelve el total y la lista de resultados."""
    # Paso 1: buscar los números de los artículos.
    parametros = parametros_comunes()
    parametros.update({
        "term": texto,
        "retmode": "json",
        "retmax": por_pagina,
        "retstart": (pagina - 1) * por_pagina,
        # Sin esto, PubMed ordena por fecha y mezcla artículos poco relacionados.
        "sort": "relevance",
    })
    resultado = pedir("esearch.fcgi", parametros).json().get("esearchresult") or {}
    total = int(resultado.get("count") or 0)
    numeros = resultado.get("idlist") or []
    if not numeros:
        return {"total": total, "pagina": pagina, "resultados": []}

    # Paso 2: pedir los datos completos de esos artículos.
    parametros = parametros_comunes()
    parametros.update({"id": ",".join(numeros), "retmode": "xml"})
    xml = pedir("efetch.fcgi", parametros).content
    try:
        raiz = ET.fromstring(xml)
    except ET.ParseError:
        raise ErrorDeConector("PubMed devolvió datos que no pudimos leer.")

    resultados = [normalizar(a) for a in raiz.findall("PubmedArticle")]
    return {"total": total, "pagina": pagina, "resultados": resultados}
