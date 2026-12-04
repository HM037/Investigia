# Servicios de inteligencia artificial
# -----------------------------------
# Este archivo hace una sola cosa: hablar con el servicio de IA que elija
# la persona usuaria. Es como los conectores de las bases académicas,
# pero para la IA.
#
# Tipos de servicio:
#   gemini      -> Google Gemini (formato propio de Google)
#   claude      -> Anthropic Claude (formato propio de Anthropic)
#   compatible  -> CUALQUIER servicio que use el formato de la API de OpenAI:
#                  OpenAI, DeepSeek, Mistral, Groq, OpenRouter... y también
#                  programas en tu propia computadora, como Ollama o LM Studio.
#
# ¿De dónde sale la clave?
#   1. De la persona: la escribe en la página «Asistente IA», queda solo en su
#      navegador y llega con cada pedido. Se usa en ese momento y NO se guarda.
#   2. Si la persona no puso nada, se usa la configuración del archivo .env.

import ipaddress
import os
import re
import socket
from urllib.parse import urlsplit

import httpx

TIEMPO_ESPERA = 90  # segundos: un análisis puede tardar
MAXIMO_MODELOS = 300  # para no llenar la lista de la página

PROVEEDORES = {
    "gemini": {"nombre": "Gemini", "empresa": "Google", "clave": "GEMINI_API_KEY",
               "variable_modelo": "GEMINI_MODELO", "modelo": "gemini-3.8-flash",
               "donde": "https://aistudio.google.com/apikey"},
    "claude": {"nombre": "Claude", "empresa": "Anthropic", "clave": "ANTHROPIC_API_KEY",
               "variable_modelo": "CLAUDE_MODELO", "modelo": "claude-haiku-5-5",
               "donde": "https://console.anthropic.com/settings/keys"},
    "compatible": {"nombre": "Servicio compatible con OpenAI", "empresa": "otro servicio",
                   "clave": "IA_COMPATIBLE_API_KEY", "variable_modelo": "IA_COMPATIBLE_MODELO",
                   "modelo": "", "donde": None},
}

# Servicios conocidos que usan el formato de OpenAI. La persona puede elegir
# uno de estos o escribir otra dirección.
SERVICIOS_COMPATIBLES = [
    {"id": "openai", "nombre": "OpenAI", "url": "https://api.openai.com/v1",
     "donde": "https://platform.openai.com/api-keys"},
    {"id": "deepseek", "nombre": "DeepSeek", "url": "https://api.deepseek.com/v1",
     "donde": "https://platform.deepseek.com/api_keys"},
    {"id": "mistral", "nombre": "Mistral", "url": "https://api.mistral.ai/v1",
     "donde": "https://console.mistral.ai/api-keys"},
    {"id": "groq", "nombre": "Groq", "url": "https://api.groq.com/openai/v1",
     "donde": "https://console.groq.com/keys"},
    {"id": "openrouter", "nombre": "OpenRouter", "url": "https://openrouter.ai/api/v1",
     "donde": "https://openrouter.ai/keys"},
    {"id": "ollama", "nombre": "Ollama (en esta computadora)", "url": "http://localhost:11434/v1",
     "donde": None, "sin_clave": True},
    {"id": "lmstudio", "nombre": "LM Studio (en esta computadora)", "url": "http://localhost:1234/v1",
     "donde": None, "sin_clave": True},
    {"id": "otro", "nombre": "Otro servicio (escribe la dirección)", "url": "", "donde": None},
]

# Gemini y Claude ponen el modelo DENTRO de la dirección web: solo dejamos
# letras, números, puntos y guiones. En los servicios compatibles el modelo
# va dentro del mensaje, y algunos usan / o : (por ejemplo "llama3.1:8b").
MODELO_EN_DIRECCION = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
MODELO_EN_MENSAJE = re.compile(r"^[A-Za-z0-9._:/@+-]{1,120}$")


class ErrorDeIA(Exception):
    """Error con un mensaje pensado para la persona usuaria."""


# ---------- Comprobar la dirección de un servicio compatible ----------

def es_local(host):
    return host in ("localhost", "127.0.0.1", "::1")


def validar_url(url):
    """Revisa la dirección que escribió la persona antes de usarla.
    Por seguridad: se exige https (salvo programas en esta computadora) y no se
    permiten direcciones de redes internas, para que nadie use InvestigIA
    para entrar en otros equipos de la red."""
    url = (url or "").strip().rstrip("/")
    partes = urlsplit(url)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ErrorDeIA("Escribe una dirección completa, que empiece con https://")
    if partes.username or partes.password or partes.query or partes.fragment:
        raise ErrorDeIA("La dirección no puede llevar usuario, contraseña ni parámetros (?).")
    host = partes.hostname.lower()

    if es_local(host):
        # En internet (ENTORNO=produccion) no se permite, salvo que se diga lo contrario.
        por_defecto = "no" if os.getenv("ENTORNO", "").strip().lower() == "produccion" else "si"
        # "or" también cubre la línea vacía «PERMITIR_IA_LOCAL=» del archivo .env.
        if (os.getenv("PERMITIR_IA_LOCAL") or por_defecto).strip().lower() in ("no", "false", "0"):
            raise ErrorDeIA("Este servidor no permite usar programas de IA locales.")
        return url
    if partes.scheme != "https":
        raise ErrorDeIA("Por seguridad, la dirección debe empezar con https:// "
                        "(solo los programas en esta computadora pueden usar http://).")
    # Si escribieron números (por ejemplo https://192.168.1.10), los revisamos directamente.
    try:
        direcciones = {str(ipaddress.ip_address(host.strip("[]")))}
    except ValueError:
        # Si es un nombre, preguntamos a qué números corresponde.
        try:
            direcciones = {info[4][0] for info in socket.getaddrinfo(host, partes.port or 443)}
        except socket.gaierror:
            raise ErrorDeIA(f"No se encontró el servidor «{host}». Revisa la dirección.")
    for ip in direcciones:
        ip = ipaddress.ip_address(ip.split("%")[0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            raise ErrorDeIA("Esa dirección apunta a una red interna y no se puede usar.")
    return url


def nombre_compatible(servicio, url):
    """Nombre para mostrar: el del servicio conocido o, si no, el del servidor."""
    for s in SERVICIOS_COMPATIBLES:
        if s["id"] == servicio and s["id"] != "otro":
            return s["nombre"].replace(" (en esta computadora)", "")
    return urlsplit(url).hostname or "servicio compatible"


# ---------- Configuración del servidor (.env) ----------

def configuracion():
    """¿Tiene el SERVIDOR una configuración de IA propia en .env?
    (La de la persona usuaria no pasa por aquí: llega con cada pedido.)"""
    clave_proveedor = (os.getenv("IA_PROVEEDOR") or "gemini").strip().lower()
    if clave_proveedor not in PROVEEDORES:
        return {"activa": False, "proveedor": clave_proveedor, "nombre_proveedor": None, "modelo": None}
    datos = PROVEEDORES[clave_proveedor]
    modelo = (os.getenv(datos["variable_modelo"]) or datos["modelo"]).strip()
    clave = (os.getenv(datos["clave"]) or "").strip()
    if clave_proveedor == "compatible":
        url = (os.getenv("IA_COMPATIBLE_URL") or "").strip()
        activa = bool(url and modelo)
        nombre = urlsplit(url).hostname if url else datos["nombre"]
    else:
        activa, nombre = bool(clave), datos["nombre"]
    return {"activa": activa, "proveedor": clave_proveedor, "nombre_proveedor": nombre, "modelo": modelo}


# ---------- Decidir qué usar ----------

def resolver(credenciales=None, exigir_modelo=True):
    """Decide servicio, dirección, modelo y clave.
    credenciales viene de la persona: {"proveedor", "clave", "modelo", "url", "servicio"}."""
    c = credenciales or {}
    proveedor = (c.get("proveedor") or "").strip().lower()
    clave = (c.get("clave") or "").strip()
    url = (c.get("url") or "").strip()
    de_la_persona = bool(clave) or (proveedor == "compatible" and url)

    if de_la_persona:
        if proveedor not in PROVEEDORES:
            raise ErrorDeIA("Elige un servicio de IA.")
        modelo = (c.get("modelo") or "").strip() or PROVEEDORES[proveedor]["modelo"]
        origen, servicio = "usuario", c.get("servicio")
    else:
        config = configuracion()
        if not config["activa"]:
            raise ErrorDeIA("El asistente está desactivado: escribe tu clave de IA "
                            "en la sección «Tu clave de inteligencia artificial».")
        proveedor, modelo = config["proveedor"], config["modelo"]
        clave = (os.getenv(PROVEEDORES[proveedor]["clave"]) or "").strip()
        url = (os.getenv("IA_COMPATIBLE_URL") or "").strip()
        origen, servicio = "servidor", None

    if proveedor == "compatible":
        url = validar_url(url)
        nombre = nombre_compatible(servicio, url)
        patron = MODELO_EN_MENSAJE
    else:
        url = None
        nombre = PROVEEDORES[proveedor]["nombre"]
        patron = MODELO_EN_DIRECCION

    if not modelo:
        if exigir_modelo:
            raise ErrorDeIA("Escribe el nombre del modelo, o pulsa «Guardar y probar» "
                            "para ver la lista de modelos disponibles.")
    elif not patron.match(modelo):
        raise ErrorDeIA(f"El nombre del modelo «{modelo}» tiene caracteres no permitidos.")

    return {"proveedor": proveedor, "nombre": nombre, "modelo": modelo, "clave": clave,
            "url": url, "origen": origen}


# ---------- Enviar pedidos y traducir errores ----------

def pedir(metodo, url, uso, **opciones):
    try:
        return httpx.request(metodo, url, timeout=TIEMPO_ESPERA, **opciones)
    except httpx.TimeoutException:
        raise ErrorDeIA("La IA tardó demasiado en responder. Prueba con menos documentos.")
    except httpx.HTTPError:
        if uso.get("url") and es_local(urlsplit(uso["url"]).hostname or ""):
            raise ErrorDeIA(f"No se pudo conectar con {uso['nombre']} en esta computadora. "
                            "Revisa que el programa esté abierto.")
        raise ErrorDeIA(f"No se pudo conectar con {uso['nombre']}. Revisa la dirección y tu conexión a internet.")


def mensaje_del_servicio(respuesta):
    """Saca el texto del error que explica el servicio (recortado)."""
    try:
        datos = respuesta.json()
        error = datos.get("error") if isinstance(datos, dict) else None
        texto = error.get("message") if isinstance(error, dict) else (error or datos.get("message"))
        return str(texto)[:200] if texto else ""
    except Exception:
        return ""


def revisar_errores(respuesta, uso):
    codigo = respuesta.status_code
    if codigo == 200:
        return
    nombre, modelo = uso["nombre"], uso["modelo"]
    if uso["origen"] == "usuario":
        cual = "tu clave"
    else:
        cual = f"la clave {PROVEEDORES[uso['proveedor']]['clave']} del archivo .env"
    detalle = mensaje_del_servicio(respuesta)
    if codigo in (401, 403) or (codigo == 400 and "API key" in respuesta.text):
        raise ErrorDeIA(f"{nombre} rechazó {cual}. Revisa que esté completa y vigente.")
    if codigo == 404:
        raise ErrorDeIA(f"{nombre} no reconoce el modelo «{modelo}» o la dirección. Revisa ambos.")
    if codigo == 429:
        raise ErrorDeIA(f"Se agotó la cuota de {nombre} por ahora. Espera un momento o revisa tu plan.")
    if codigo >= 500:
        raise ErrorDeIA(f"{nombre} tiene problemas en este momento (código {codigo}). Intenta más tarde.")
    raise ErrorDeIA(f"{nombre} respondió con un error (código {codigo})." + (f" Dice: {detalle}" if detalle else ""))


URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models"
URL_CLAUDE = "https://api.anthropic.com/v1"


def encabezados(uso):
    if uso["proveedor"] == "gemini":
        return {"x-goog-api-key": uso["clave"]}
    if uso["proveedor"] == "claude":
        return {"x-api-key": uso["clave"], "anthropic-version": "2023-06-01"}
    # Servicios compatibles: la clave va como "Bearer". Los programas locales no la necesitan.
    return {"Authorization": f"Bearer {uso['clave']}"} if uso["clave"] else {}


def quitar_razonamiento(texto):
    """Algunos modelos escriben su razonamiento entre <think> y </think>: lo quitamos."""
    return re.sub(r"<think>.*?</think>", "", texto or "", flags=re.DOTALL)


# ---------- Pedir una respuesta ----------

def llamar(uso, instrucciones, mensaje, esquema):
    """Envía las instrucciones y el mensaje al servicio y devuelve el texto de la respuesta."""
    if uso["proveedor"] == "gemini":
        cuerpo = {
            "systemInstruction": {"parts": [{"text": instrucciones}]},
            "contents": [{"role": "user", "parts": [{"text": mensaje}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json",
                                 "responseJsonSchema": esquema},
        }
        respuesta = pedir("POST", f"{URL_GEMINI}/{uso['modelo']}:generateContent", uso,
                          json=cuerpo, headers=encabezados(uso))
        revisar_errores(respuesta, uso)
        candidatos = respuesta.json().get("candidates") or []
        if not candidatos:
            raise ErrorDeIA("Gemini no devolvió ninguna respuesta. Intenta de nuevo.")
        partes = (candidatos[0].get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in partes if not p.get("thought"))

    if uso["proveedor"] == "claude":
        cuerpo = {"model": uso["modelo"], "max_tokens": 4000, "temperature": 0.2,
                  "system": instrucciones, "messages": [{"role": "user", "content": mensaje}]}
        respuesta = pedir("POST", f"{URL_CLAUDE}/messages", uso, json=cuerpo, headers=encabezados(uso))
        revisar_errores(respuesta, uso)
        bloques = respuesta.json().get("content") or []
        return "".join(b.get("text", "") for b in bloques if b.get("type") == "text")

    # Servicio compatible con OpenAI: /chat/completions
    cuerpo = {"model": uso["modelo"], "temperature": 0.2,
              "messages": [{"role": "system", "content": instrucciones},
                           {"role": "user", "content": mensaje}]}
    respuesta = pedir("POST", f"{uso['url']}/chat/completions", uso, json=cuerpo, headers=encabezados(uso))
    if respuesta.status_code == 400 and "temperature" in respuesta.text:
        # Algunos modelos no aceptan cambiar la temperatura: probamos sin ella.
        del cuerpo["temperature"]
        respuesta = pedir("POST", f"{uso['url']}/chat/completions", uso, json=cuerpo, headers=encabezados(uso))
    revisar_errores(respuesta, uso)
    try:
        contenido = respuesta.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError):
        raise ErrorDeIA(f"{uso['nombre']} respondió en un formato que no conocemos.")
    if isinstance(contenido, list):  # algunos servicios devuelven partes
        contenido = "".join(p.get("text", "") for p in contenido if isinstance(p, dict))
    return quitar_razonamiento(contenido)


# ---------- Probar la clave y listar modelos ----------

def listar_modelos(uso):
    """Pide al servicio la lista de modelos. No gasta cuota de uso."""
    if uso["proveedor"] == "gemini":
        respuesta = pedir("GET", URL_GEMINI, uso, params={"pageSize": 1000}, headers=encabezados(uso))
        revisar_errores(respuesta, uso)
        modelos = [m.get("name", "").replace("models/", "") for m in respuesta.json().get("models") or []
                   if "generateContent" in (m.get("supportedGenerationMethods") or [])]
    elif uso["proveedor"] == "claude":
        respuesta = pedir("GET", f"{URL_CLAUDE}/models", uso, params={"limit": 1000}, headers=encabezados(uso))
        revisar_errores(respuesta, uso)
        modelos = [m.get("id") for m in respuesta.json().get("data") or []]
    else:
        respuesta = pedir("GET", f"{uso['url']}/models", uso, headers=encabezados(uso))
        revisar_errores(respuesta, uso)
        try:
            modelos = [m.get("id") for m in respuesta.json().get("data") or []]
        except (ValueError, AttributeError):
            raise ErrorDeIA(f"La dirección respondió, pero no parece un servicio compatible con OpenAI.")
    return sorted({m for m in modelos if m})[:MAXIMO_MODELOS]


def probar(credenciales):
    """Comprueba la clave y la dirección, y devuelve los modelos disponibles."""
    uso = resolver(credenciales, exigir_modelo=False)
    modelos = listar_modelos(uso)
    return {"proveedor": uso["nombre"], "modelo": uso["modelo"], "origen": uso["origen"],
            "modelo_encontrado": bool(uso["modelo"]) and uso["modelo"] in modelos,
            "modelos": modelos}
