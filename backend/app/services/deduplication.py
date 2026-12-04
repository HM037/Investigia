# Detección de duplicados
# -----------------------
# El mismo artículo puede aparecer en OpenAlex, en Crossref y en ERIC.
# Aquí lo reconocemos para mostrarlo una sola vez, indicando todas
# las fuentes donde se encontró.
#
# Regla (la del plan del proyecto):
#   1. Si el trabajo tiene DOI, el DOI lo identifica.
#   2. Si no tiene DOI, usamos el título normalizado y el año.
#      No usamos el autor porque cada fuente lo escribe distinto
#      ("Pardee, M. L." en ERIC y "M. L. Pardee" en otras).

import re
import unicodedata


def normalizar_texto(texto):
    """Minúsculas, sin tildes y sin signos: 'Alfabetización, braille!' -> 'alfabetizacion braille'."""
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(letra for letra in texto if not unicodedata.combining(letra))
    texto = re.sub(r"[^a-z0-9]+", " ", texto.lower())
    return texto.strip()


def clave_de(resultado):
    """Devuelve la 'huella' del trabajo para compararlo con los demás."""
    doi = resultado.get("doi")
    if doi:
        doi = doi.lower().replace("https://doi.org/", "").replace("http://doi.org/", "")
        return "doi:" + doi
    return "titulo:" + normalizar_texto(resultado.get("titulo")) + "|" + str(resultado.get("anio"))


# Datos que podemos completar con otra fuente si la primera no los trae.
CAMPOS_COMPLETABLES = (
    "doi", "revista", "idioma", "resumen", "enlace_texto_completo",
    "acceso_abierto", "citas", "revisado_por_pares",
    "autores_detalle", "volumen", "numero", "paginas",
)


def unir(original, repetido):
    """Agrega la fuente del repetido y completa los datos que falten."""
    if repetido["fuente"] not in original["fuentes"]:
        original["fuentes"].append(repetido["fuente"])
    for campo in CAMPOS_COMPLETABLES:
        if original.get(campo) is None and repetido.get(campo) is not None:
            original[campo] = repetido[campo]


def quitar_duplicados(resultados):
    """Recibe la lista mezclada de todas las fuentes y devuelve una sin repetidos.
    Se conserva el orden: el primero que aparece es el que se queda."""
    vistos = {}
    unicos = []
    for resultado in resultados:
        clave = clave_de(resultado)
        if clave in vistos:
            unir(vistos[clave], resultado)
        else:
            copia = dict(resultado)
            copia["fuentes"] = [resultado["fuente"]]
            del copia["fuente"]
            vistos[clave] = copia
            unicos.append(copia)
    return unicos
