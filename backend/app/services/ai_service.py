# Asistente de inteligencia artificial (opcional)
# ----------------------------------------------
# Analiza las investigaciones que la persona elige de su biblioteca.
#
# Reglas del proyecto para la IA:
#   - Es opcional: sin clave, queda desactivada y el resto funciona igual.
#   - Solo trabaja con los datos guardados (título, autores, año, revista y
#     resumen). No lee el texto completo ni busca en internet.
#   - Separa tres cosas: lo que dicen los documentos, lo que interpreta la IA
#     y lo que no se pudo verificar.
#   - Nunca debe inventar autores, citas, DOI ni resultados. Por eso le pedimos
#     que cite el número de cada documento, y aquí comprobamos esas citas.
#
# La conexión con cada servicio (Gemini, Claude o cualquiera compatible con
# OpenAI) está en ia_proveedores.py.

import json

from app.services import ia_proveedores
from app.services.ia_proveedores import ErrorDeIA  # noqa: F401  (lo usan las rutas)

MAXIMO_DOCUMENTOS = 10

TAREAS = {
    "resumen": "Resume cada documento en dos o tres frases y luego da una visión de conjunto.",
    "metodologia": "Identifica el objetivo, el tipo de estudio, la metodología, los participantes "
                   "y los instrumentos de cada documento.",
    "resultados": "Extrae los resultados principales y las conclusiones de cada documento.",
    "comparar": "Compara los documentos: en qué coinciden, en qué se diferencian "
                "(objetivos, métodos, poblaciones, resultados) y qué aporta cada uno.",
    "vacios": "Identifica vacíos de investigación: temas, poblaciones, contextos o métodos "
              "que estos documentos no cubren o que señalan como pendientes.",
    "estado_arte": "Organiza los documentos como apoyo para un estado del arte: agrúpalos por "
                   "temas o enfoques y señala la evolución en el tiempo y las tendencias.",
}

NOMBRES_TAREAS = {
    "resumen": "Resumir",
    "metodologia": "Objetivos y metodología",
    "resultados": "Resultados y conclusiones",
    "comparar": "Comparar investigaciones",
    "vacios": "Vacíos de investigación",
    "estado_arte": "Apoyo para un estado del arte",
}

INSTRUCCIONES = """Eres un asistente de investigación académica para docentes e investigadores.
Trabajas SOLO con los datos de los documentos numerados que te entrega el usuario:
título, autores, año, revista y resumen. No tienes el texto completo ni acceso a internet.

Reglas obligatorias:
1. No inventes autores, citas textuales, DOI, cifras, resultados ni documentos.
2. En "hallazgos" pon solo información que aparece de forma explícita en los datos.
   Cada hallazgo debe indicar en "fuentes" los números de los documentos de donde sale.
3. En "interpretaciones" pon tus análisis, comparaciones, agrupaciones o inferencias.
   Indica en "fuentes" los documentos en que se basan.
4. En "no_verificable" anota lo que la tarea pide pero no se puede saber con esos datos
   (por ejemplo, la metodología si el resumen no la menciona, o un documento sin resumen).
5. "respuesta_breve" es una síntesis de dos a cuatro frases.
6. Escribe en español claro, con frases cortas. Traduce al español lo que esté en otro idioma.
7. Responde únicamente con un objeto JSON con las claves:
   respuesta_breve, hallazgos, interpretaciones, no_verificable."""

# Forma exacta que debe tener la respuesta (esquema JSON).
ESQUEMA_RESPUESTA = {
    "type": "object",
    "properties": {
        "respuesta_breve": {"type": "string"},
        "hallazgos": {"type": "array", "items": {
            "type": "object",
            "properties": {"texto": {"type": "string"},
                           "fuentes": {"type": "array", "items": {"type": "integer"}}},
            "required": ["texto", "fuentes"]}},
        "interpretaciones": {"type": "array", "items": {
            "type": "object",
            "properties": {"texto": {"type": "string"},
                           "fuentes": {"type": "array", "items": {"type": "integer"}}},
            "required": ["texto", "fuentes"]}},
        "no_verificable": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["respuesta_breve", "hallazgos", "interpretaciones", "no_verificable"],
}


# ---------- Preparar el mensaje ----------

def describir_documentos(documentos):
    """Arma el texto con los documentos numerados [1], [2]..."""
    bloques = []
    for numero, d in enumerate(documentos, start=1):
        autores = ", ".join(d.get("autores") or []) or "No indicados"
        bloques.append(
            f"[{numero}]\n"
            f"Título: {d.get('titulo')}\n"
            f"Autores: {autores}\n"
            f"Año: {d.get('anio') or 'No indicado'}\n"
            f"Revista o fuente: {d.get('revista') or 'No indicada'}\n"
            f"Resumen: {d.get('resumen') or 'SIN RESUMEN DISPONIBLE'}"
        )
    return "\n\n".join(bloques)


def armar_mensaje(tarea, indicacion, documentos):
    texto = f"Tarea: {TAREAS[tarea]}\n"
    if indicacion:
        texto += f"Indicación adicional de la persona usuaria: {indicacion}\n"
    texto += f"\nDocumentos ({len(documentos)}):\n\n" + describir_documentos(documentos)
    return texto


# ---------- Leer y comprobar la respuesta ----------

def extraer_json(texto):
    """La respuesta debería ser JSON puro, pero a veces viene rodeada de texto
    o de ```json ... ```. Tomamos desde la primera { hasta la última }."""
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio == -1 or fin == -1:
        raise ErrorDeIA("La IA no respondió en el formato esperado. Intenta de nuevo.")
    try:
        return json.loads(texto[inicio:fin + 1])
    except json.JSONDecodeError:
        raise ErrorDeIA("La IA no respondió en el formato esperado. Intenta de nuevo.")


def comprobar(resultado, documentos):
    """Revisa que cada punto cite documentos que existen.
    Un hallazgo sin fuente válida no se puede verificar: lo pasamos a 'no_verificable'."""
    cantidad = len(documentos)
    advertencias = []

    def limpiar_fuentes(punto):
        fuentes = []
        for f in punto.get("fuentes") or []:
            if isinstance(f, int) and 1 <= f <= cantidad and f not in fuentes:
                fuentes.append(f)
        return fuentes

    hallazgos, no_verificable = [], [str(x) for x in resultado.get("no_verificable") or [] if x]
    for punto in resultado.get("hallazgos") or []:
        texto = str(punto.get("texto") or "").strip()
        if not texto:
            continue
        fuentes = limpiar_fuentes(punto)
        if fuentes:
            hallazgos.append({"texto": texto, "fuentes": sorted(fuentes)})
        else:
            no_verificable.append(f"Sin fuente comprobable: {texto}")
            advertencias.append("Un punto que la IA presentó como hallazgo no citaba un documento "
                                "válido. Se movió a «Lo que no se pudo verificar».")

    interpretaciones = []
    for punto in resultado.get("interpretaciones") or []:
        texto = str(punto.get("texto") or "").strip()
        if texto:
            interpretaciones.append({"texto": texto, "fuentes": sorted(limpiar_fuentes(punto))})

    # Documentos sin resumen: la IA solo vio su título.
    for numero, d in enumerate(documentos, start=1):
        if not d.get("resumen"):
            advertencias.append(f"El documento {numero} no tiene resumen: la IA solo vio sus datos básicos.")

    return {
        "respuesta_breve": str(resultado.get("respuesta_breve") or "").strip(),
        "hallazgos": hallazgos,
        "interpretaciones": interpretaciones,
        "no_verificable": no_verificable,
        "advertencias": list(dict.fromkeys(advertencias)),  # sin repetidas
    }


def analizar(tarea, indicacion, documentos, credenciales=None):
    """Envía los documentos a la IA y devuelve el resultado comprobado."""
    if tarea not in TAREAS:
        raise ErrorDeIA("Esa tarea no existe.")
    if not documentos:
        raise ErrorDeIA("Elige al menos una investigación.")
    if tarea == "comparar" and len(documentos) < 2:
        raise ErrorDeIA("Para comparar, elige al menos dos investigaciones.")

    uso = ia_proveedores.resolver(credenciales)
    mensaje = armar_mensaje(tarea, indicacion, documentos[:MAXIMO_DOCUMENTOS])
    # Algunos servicios no aceptan un esquema JSON aparte: lo incluimos también en las instrucciones.
    instrucciones = INSTRUCCIONES + "\n\nForma del JSON:\n" + json.dumps(ESQUEMA_RESPUESTA)
    texto = ia_proveedores.llamar(uso, instrucciones, mensaje, ESQUEMA_RESPUESTA)
    resultado = comprobar(extraer_json(texto), documentos)
    # Guardamos qué servicio se usó, pero NUNCA la clave.
    resultado["proveedor"] = uso["nombre"]
    resultado["modelo"] = uso["modelo"]
    return resultado
