# InvestigIA - servidor principal
# Este archivo crea la aplicación y define sus rutas (direcciones).

from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import ai as rutas_ia
from app.api import auth as rutas_cuentas
from app.api import library as rutas_biblioteca
from app.api.auth import usuario_opcional
from app.database.conexion import crear_tablas
from app.services import library, search_engine
from app.services.deduplication import clave_de

# Carpeta donde está este archivo, y la carpeta "backend" que la contiene.
CARPETA_APP = Path(__file__).parent
CARPETA_BACKEND = CARPETA_APP.parent

# Leemos el archivo .env (si existe) para cargar la clave de OpenAlex.
load_dotenv(CARPETA_BACKEND / ".env")

# Creamos las tablas de la base de datos si todavía no existen.
crear_tablas()

# Creamos la aplicación y la guardamos con el nombre "app".
app = FastAPI(title="InvestigIA")

# Cabeceras de seguridad en todas las respuestas:
#   nosniff         -> el navegador no "adivina" el tipo de archivo
#   Referrer-Policy -> no se envía la dirección de InvestigIA a otros sitios
#   X-Frame-Options -> nadie puede meter InvestigIA dentro de otra página
@app.middleware("http")
async def cabeceras_de_seguridad(request: Request, call_next):
    respuesta = await call_next(request)
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["Referrer-Policy"] = "same-origin"
    respuesta.headers["X-Frame-Options"] = "DENY"
    return respuesta


# Archivos compartidos por las páginas (estilos y ajustes): /static/...
app.mount("/static", StaticFiles(directory=CARPETA_APP / "static"), name="static")

# Rutas de cuentas: registro, entrada y salida (están en app/api/auth.py).
app.include_router(rutas_cuentas.router)

# Rutas de la biblioteca personal (están en app/api/library.py).
app.include_router(rutas_biblioteca.router)

# Rutas del asistente de IA (están en app/api/ai.py). Si no hay clave en .env,
# responden que el asistente está desactivado.
app.include_router(rutas_ia.router)


# Página principal: el buscador accesible.
@app.get("/", include_in_schema=False)
def pagina_principal():
    return FileResponse(CARPETA_APP / "static" / "index.html")


# Página de la biblioteca personal.
@app.get("/biblioteca", include_in_schema=False)
def pagina_biblioteca():
    return FileResponse(CARPETA_APP / "static" / "biblioteca.html")


# Página para entrar o crear una cuenta.
@app.get("/entrar", include_in_schema=False)
def pagina_entrar():
    return FileResponse(CARPETA_APP / "static" / "entrar.html")


# Página del asistente de IA.
@app.get("/asistente", include_in_schema=False)
def pagina_asistente():
    return FileResponse(CARPETA_APP / "static" / "asistente.html")


# Ruta de comprobación: sirve para saber si el servidor está encendido.
@app.get("/api/health")
def comprobar_estado():
    return {"estado": "ok", "mensaje": "InvestigIA está funcionando"}


# Ruta del reto de la sesión 1.
@app.get("/api/saludo")
def saludar():
    return {"nombre": "Henry Martínez", "proyecto": "InvestigIA"}


# Ruta de búsqueda. Ejemplo: /api/search?q=braille&fuentes=openalex,eric
# Query(...) valida lo que llega: la búsqueda debe tener entre 2 y 300 letras,
# y por_pagina debe estar entre 1 y 50. Si no, FastAPI responde con un error.
@app.get("/api/search")
def buscar_investigaciones(
    q: str = Query(min_length=2, max_length=300),
    fuentes: str = Query(default="openalex,crossref,eric"),
    pagina: int = Query(default=1, ge=1, le=50),
    por_pagina: int = Query(default=10, ge=1, le=50),
    usuario=Depends(usuario_opcional),
):
    # "openalex,eric" -> ["openalex", "eric"], sin espacios ni repetidos.
    claves = []
    for clave in fuentes.lower().split(","):
        clave = clave.strip()
        if clave and clave not in claves:
            claves.append(clave)

    desconocidas = [c for c in claves if c not in search_engine.FUENTES]
    if not claves or desconocidas:
        disponibles = ", ".join(search_engine.FUENTES)
        raise HTTPException(
            status_code=400,
            detail=f"Elige al menos una fuente válida. Fuentes disponibles: {disponibles}.",
        )

    datos = search_engine.buscar(q.strip(), claves, por_pagina=por_pagina, pagina=pagina)

    # Si TODAS las fuentes fallaron, avisamos con un error.
    if all(f["error"] for f in datos["fuentes"]):
        mensajes = " ".join(f["error"] for f in datos["fuentes"])
        # 503 significa "servicio no disponible por ahora".
        raise HTTPException(status_code=503, detail=mensajes)

    # Si la persona entró con su cuenta, marcamos lo que ya está en su biblioteca.
    # Buscar no necesita cuenta; guardar, sí.
    guardados = library.ids_por_clave(usuario["id"] if usuario else None, datos["resultados"])
    for resultado in datos["resultados"]:
        resultado["id_biblioteca"] = guardados.get(clave_de(resultado))
    return datos
