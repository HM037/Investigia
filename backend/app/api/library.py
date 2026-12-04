# Rutas de la biblioteca personal
# -------------------------------
# Un "router" agrupa rutas relacionadas. main.py lo incluye en la aplicación.
#
#   GET    /api/library                  lista lo guardado (?coleccion=ID para filtrar)
#   POST   /api/library                  guarda una investigación
#   DELETE /api/library/{id}             la quita de la biblioteca
#   PUT    /api/library/{id}/collections indica en qué colecciones está
#   GET    /api/library/referencias      descarga las referencias APA (.rtf o .txt)
#   GET    /api/collections              lista las colecciones
#   POST   /api/collections              crea una colección
#   DELETE /api/collections/{id}         borra una colección
#
# Todas necesitan que la persona haya entrado con su cuenta:
# Depends(usuario_actual) averigua quién es y, si nadie entró, responde 401.

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.api.auth import usuario_actual
from app.services import apa, library

router = APIRouter()


# Pydantic revisa que los datos que llegan tengan la forma correcta.
# Si falta el título o un dato tiene un tipo equivocado, responde con error 422.
class AutorDetalle(BaseModel):
    apellido: str | None = None
    nombre: str | None = None


class Investigacion(BaseModel):
    titulo: str = Field(min_length=1, max_length=2000)
    autores: list[str] = []
    autores_detalle: list[AutorDetalle] | None = None
    anio: int | None = None
    revista: str | None = None
    idioma: str | None = None
    doi: str | None = None
    enlace: str | None = None
    acceso_abierto: bool | None = None
    enlace_texto_completo: str | None = None
    citas: int | None = None
    revisado_por_pares: bool | None = None
    resumen: str | None = None
    fuentes: list[str] = []
    id_fuente: str | None = None
    tipo: str | None = None
    volumen: str | None = None
    numero: str | None = None
    paginas: str | None = None


class NuevaColeccion(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)


class ColeccionesElegidas(BaseModel):
    colecciones: list[int]


@router.get("/api/library")
def ver_biblioteca(coleccion: int | None = None, usuario=Depends(usuario_actual)):
    try:
        return library.listar(usuario["id"], coleccion)
    except library.NoEncontrado as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post("/api/library")
def guardar_investigacion(investigacion: Investigacion, usuario=Depends(usuario_actual)):
    datos = investigacion.model_dump()
    identificador, nueva = library.guardar(usuario["id"], datos)
    return {"id": identificador, "nueva": nueva}


@router.delete("/api/library/{investigacion_id}")
def quitar_investigacion(investigacion_id: int, usuario=Depends(usuario_actual)):
    try:
        library.quitar(usuario["id"], investigacion_id)
    except library.NoEncontrado as error:
        raise HTTPException(status_code=404, detail=str(error))
    return {"quitada": investigacion_id}


@router.put("/api/library/{investigacion_id}/collections")
def cambiar_colecciones(investigacion_id: int, elegidas: ColeccionesElegidas, usuario=Depends(usuario_actual)):
    try:
        library.asignar_colecciones(usuario["id"], investigacion_id, elegidas.colecciones)
    except library.NoEncontrado as error:
        raise HTTPException(status_code=404, detail=str(error))
    return {"id": investigacion_id, "colecciones": elegidas.colecciones}


@router.get("/api/library/referencias")
def descargar_referencias(
    formato: str = Query(default="rtf", pattern="^(rtf|txt)$"),
    coleccion: int | None = None,
    usuario=Depends(usuario_actual),
):
    try:
        guardadas = library.listar(usuario["id"], coleccion)
    except library.NoEncontrado as error:
        raise HTTPException(status_code=404, detail=str(error))
    referencias = sorted((g["referencia_apa"] for g in guardadas), key=apa.orden_alfabetico)

    if formato == "txt":
        contenido = apa.a_texto(referencias).encode("utf-8")
        tipo = "text/plain; charset=utf-8"
    else:
        contenido = apa.a_rtf(referencias).encode("ascii")
        tipo = "application/rtf"
    # Content-Disposition le dice al navegador que lo descargue como archivo.
    encabezados = {"Content-Disposition": f'attachment; filename="referencias-apa.{formato}"'}
    return Response(content=contenido, media_type=tipo, headers=encabezados)


@router.get("/api/collections")
def ver_colecciones(usuario=Depends(usuario_actual)):
    return library.listar_colecciones(usuario["id"])


@router.post("/api/collections")
def crear_coleccion(nueva: NuevaColeccion, usuario=Depends(usuario_actual)):
    nombre = " ".join(nueva.nombre.split())  # sin espacios de más
    if not nombre:
        raise HTTPException(status_code=422, detail="Escribe un nombre para la colección.")
    try:
        return library.crear_coleccion(usuario["id"], nombre)
    except library.YaExiste as error:
        # 409 significa "conflicto": ya existe algo igual.
        raise HTTPException(status_code=409, detail=str(error))


@router.delete("/api/collections/{coleccion_id}")
def borrar_coleccion(coleccion_id: int, usuario=Depends(usuario_actual)):
    try:
        library.borrar_coleccion(usuario["id"], coleccion_id)
    except library.NoEncontrado as error:
        raise HTTPException(status_code=404, detail=str(error))
    return {"borrada": coleccion_id}
