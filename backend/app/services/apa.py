# Referencias en formato APA 7 (en español)
# ----------------------------------------
# Convierte los datos de una investigación en su referencia bibliográfica.
#
# Cada referencia se arma como una lista de "partes": trozos de texto que
# dicen si van en cursiva o no. Así la misma referencia sirve para
# la página web, para el archivo de texto y para el archivo de Word.
#
# Usamos las convenciones de APA 7 en español:
#   "y" en lugar de "&" entre autores, y "s. f." cuando no hay año.
#
# Importante: una referencia generada automáticamente puede tener errores
# (mayúsculas del título, apellidos compuestos, datos que la fuente no trae).
# Siempre hay que revisarla antes de entregar un trabajo.

import re
import unicodedata


def iniciales(nombres):
    """'Freddie L.' -> 'F. L.'   'Jean-Paul' -> 'J.-P.'"""
    if not nombres:
        return ""
    resultado = []
    for palabra in re.split(r"[\s.]+", nombres):
        if not palabra:
            continue
        partes = [p for p in palabra.split("-") if p]
        resultado.append("-".join(p[0].upper() + "." for p in partes))
    return " ".join(resultado)


def separar_nombre(nombre_completo):
    """Cuando la fuente no separa apellido y nombre, lo adivinamos:
    'Pérez, Juan' -> ('Pérez', 'Juan')   'Juan Pérez' -> ('Pérez', 'Juan').
    Con apellidos compuestos ('Juan Pérez Gómez') se equivoca: por eso avisamos."""
    if "," in nombre_completo:
        apellido, _, nombres = nombre_completo.partition(",")
        return apellido.strip(), nombres.strip()
    palabras = nombre_completo.split()
    if len(palabras) == 1:
        return palabras[0], ""
    return palabras[-1], " ".join(palabras[:-1])


def posible_apellido_compuesto(nombre_completo):
    """¿Puede tener dos apellidos? 'Gelver Pérez Pulido' sí; 'Elizabeth R. Hoskin' no,
    porque 'R.' es una inicial. Contamos las palabras que no son iniciales."""
    if "," in nombre_completo:
        return False
    palabras = [p for p in nombre_completo.split() if len(p.rstrip(".")) > 1]
    return len(palabras) > 2


def autor_apa(apellido, nombres):
    """('Pérez Gómez', 'Juan Carlos') -> 'Pérez Gómez, J. C.'"""
    letras = iniciales(nombres)
    return f"{apellido}, {letras}" if letras else apellido


def lista_de_autores(datos):
    """Devuelve (texto de autores, aviso). El aviso dice si hubo que adivinar apellidos."""
    aviso = None
    detalle = datos.get("autores_detalle")
    if detalle:
        autores = [autor_apa(a.get("apellido") or "", a.get("nombre")) for a in detalle if a.get("apellido")]
    else:
        nombres = datos.get("autores") or []
        autores = [autor_apa(*separar_nombre(n)) for n in nombres]
        if any(posible_apellido_compuesto(n) for n in nombres):
            aviso = "Revisa los apellidos: la fuente no los separa del nombre."

    if not autores:
        return "", aviso
    if len(autores) == 1:
        texto = autores[0]
    elif len(autores) <= 20:
        texto = ", ".join(autores[:-1]) + " y " + autores[-1]
    else:
        # APA 7: con más de 20 autores, los primeros 19, puntos suspensivos y el último.
        texto = ", ".join(autores[:19]) + ", . . . " + autores[-1]
    return texto, aviso


def con_punto(texto):
    """Agrega punto final, salvo que ya termine en . ? o !"""
    texto = texto.strip()
    return texto if texto[-1:] in ".?!" else texto + "."


def referencia(datos):
    """Arma la referencia APA. Devuelve {"partes": [...], "texto": "...", "aviso": ...}."""
    partes = []

    def agregar(texto, cursiva=False):
        if texto:
            partes.append({"texto": texto, "cursiva": cursiva})

    autores, aviso = lista_de_autores(datos)
    anio = f"({datos['anio']})." if datos.get("anio") else "(s. f.)."
    titulo = (datos.get("titulo") or "Sin título").strip()
    revista = datos.get("revista")
    es_articulo = datos.get("tipo") == "articulo" and revista

    # 1. Autores y año. Sin autores, el título ocupa su lugar.
    if autores:
        agregar(con_punto(autores) + " " + anio + " ")
        titulo_va_aparte = True
    else:
        if es_articulo:
            agregar(con_punto(titulo) + " " + anio + " ")
        else:
            agregar(titulo, cursiva=True)
            agregar(("" if titulo[-1:] in "?!" else ".") + " " + anio + " ")
        titulo_va_aparte = False

    # 2. Título y datos de publicación.
    if es_articulo:
        if titulo_va_aparte:
            agregar(con_punto(titulo) + " ")
        agregar(revista, cursiva=True)
        if datos.get("volumen"):
            agregar(", ")
            agregar(str(datos["volumen"]), cursiva=True)
            if datos.get("numero"):
                agregar(f"({datos['numero']})")
        if datos.get("paginas"):
            # APA usa la raya corta (–) entre páginas: 120–130.
            agregar(", " + str(datos["paginas"]).replace("-", "–"))
        agregar(". ")
    else:
        if titulo_va_aparte:
            agregar(titulo, cursiva=True)
            agregar("" if titulo[-1:] in "?!" else ".")
            agregar(" ")
        if revista:
            agregar(con_punto(revista) + " ")

    # 3. DOI o dirección web (sin punto al final, como pide APA).
    enlace = datos.get("doi") or datos.get("enlace")
    agregar(enlace)

    # Quitamos el espacio sobrante al final.
    if partes:
        partes[-1]["texto"] = partes[-1]["texto"].rstrip()
    texto = "".join(p["texto"] for p in partes)
    return {"partes": partes, "texto": texto, "aviso": aviso}


def orden_alfabetico(referencia_apa):
    """Clave para ordenar: sin tildes y sin distinguir mayúsculas."""
    texto = unicodedata.normalize("NFKD", referencia_apa["texto"])
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


# ---------- Exportar ----------

def a_texto(referencias):
    """Lista de referencias en texto simple (las cursivas se pierden)."""
    lineas = ["Referencias", ""]
    for r in referencias:
        lineas.append(r["texto"])
        lineas.append("")
    return "\n".join(lineas)


def escapar_rtf(texto):
    """RTF solo admite letras básicas. Las tildes y la ñ se escriben como códigos."""
    salida = []
    for letra in texto:
        if letra in "\\{}":
            salida.append("\\" + letra)
        elif ord(letra) < 128:
            salida.append(letra)
        else:
            # Cada letra especial se escribe como \uNÚMERO? (en UTF-16).
            datos = letra.encode("utf-16-le")
            for i in range(0, len(datos), 2):
                codigo = int.from_bytes(datos[i:i + 2], "little", signed=True)
                salida.append(f"\\u{codigo}?")
    return "".join(salida)


def a_rtf(referencias):
    """Documento para Word con el formato de APA 7: título 'Referencias' como
    encabezado de nivel 1, doble espacio y sangría francesa de 1,27 cm."""
    cuerpo = []
    for r in referencias:
        trozos = []
        for parte in r["partes"]:
            texto = escapar_rtf(parte["texto"])
            trozos.append("{\\i " + texto + "}" if parte["cursiva"] else texto)
        # \fi-720\li720 = sangría francesa; \sl480\slmult1 = doble espacio.
        cuerpo.append("{\\pard\\sl480\\slmult1\\fi-720\\li720 " + "".join(trozos) + "\\par}")
    return (
        "{\\rtf1\\ansi\\ansicpg1252\\deff0\\deflang3082"
        "{\\fonttbl{\\f0\\froman Times New Roman;}}"
        "{\\stylesheet{\\s0 Normal;}{\\s1\\qc\\b\\outlinelevel0 heading 1;}}"
        "\\paperw12240\\paperh15840\\margl1440\\margr1440\\margt1440\\margb1440"
        "\\f0\\fs24\n"
        "{\\pard\\s1\\qc\\b\\outlinelevel0\\sl480\\slmult1 Referencias\\par}\n"
        + "\n".join(cuerpo)
        + "\n}"
    )
