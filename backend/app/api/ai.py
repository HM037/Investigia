# Rutas del asistente de IA
# -------------------------
#   GET    /api/ai/estado          ¿Tiene el servidor clave propia? Servicios disponibles.
#   POST   /api/ai/probar          Comprueba la clave de la persona usuaria
#   POST   /api/ai/analyze         Analiza investigaciones de la biblioteca
#
# La clave de la persona llega en el CUERPO del pedido (nunca en la dirección),
# se usa para llamar a Gemini o Claude y no se guarda en ningún lado.
#   GET    /api/ai/analyses        Análisis anteriores
#   DELETE /api/ai/analyses/{id}   Borra un análisis anterior

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.auth import usuario_actual
from app.services import ai_service, ia_proveedores, library

router = APIRouter()


class Credenciales(BaseModel):
    proveedor: Literal["gemini", "claude", "compatible"] | None = None
    clave: str | None = Field(default=None, max_length=500)
    modelo: str | None = Field(default=None, max_length=120)
    # Solo para servicios compatibles con OpenAI:
    url: str | None = Field(default=None, max_length=300)
    servicio: str | None = Field(default=None, max_length=30)


class PedidoDeAnalisis(Credenciales):
    ids: list[int] = Field(min_length=1, max_length=ai_service.MAXIMO_DOCUMENTOS)
    tarea: Literal["resumen", "metodologia", "resultados", "comparar", "vacios", "estado_arte"]
    indicacion: str | None = Field(default=None, max_length=500)


def credenciales_de(pedido):
    return {"proveedor": pedido.proveedor, "clave": pedido.clave, "modelo": pedido.modelo,
            "url": pedido.url, "servicio": pedido.servicio}


def hay_credenciales(pedido):
    return bool((pedido.clave or "").strip()) or (pedido.proveedor == "compatible" and bool((pedido.url or "").strip()))


@router.get("/api/ai/estado")
def estado_ia():
    config = ia_proveedores.configuracion()
    return {
        # ¿Tiene el servidor su propia clave en .env? (sirve si la persona no pone la suya)
        "servidor_tiene_clave": config["activa"],
        "proveedor_servidor": config.get("nombre_proveedor"),
        "modelo_servidor": config["modelo"],
        "tareas": ai_service.NOMBRES_TAREAS,
        "maximo_documentos": ai_service.MAXIMO_DOCUMENTOS,
        # Datos de cada servicio para la página: nombre, modelo sugerido y dónde sacar la clave.
        "proveedores": {
            clave: {"nombre": d["nombre"], "empresa": d["empresa"], "modelo": d["modelo"], "donde": d["donde"]}
            for clave, d in ia_proveedores.PROVEEDORES.items()
        },
        # Servicios conocidos compatibles con OpenAI (con su dirección).
        "servicios_compatibles": ia_proveedores.SERVICIOS_COMPATIBLES,
    }


@router.post("/api/ai/probar")
def probar_clave(credenciales: Credenciales, usuario=Depends(usuario_actual)):
    try:
        return ia_proveedores.probar(credenciales_de(credenciales))
    except ai_service.ErrorDeIA as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/api/ai/analyze")
def analizar(pedido: PedidoDeAnalisis, usuario=Depends(usuario_actual)):
    if not hay_credenciales(pedido) and not ia_proveedores.configuracion()["activa"]:
        # 503: el servicio no está disponible (no hay clave de la persona ni del servidor).
        raise HTTPException(status_code=503, detail="El asistente está desactivado: escribe tu clave de IA "
                            "en la sección «Tu clave de inteligencia artificial».")
    ids = list(dict.fromkeys(pedido.ids))  # sin repetidos, en el mismo orden
    try:
        documentos = library.obtener_varias(usuario["id"], ids)
    except library.NoEncontrado as error:
        raise HTTPException(status_code=404, detail=str(error))

    indicacion = (pedido.indicacion or "").strip() or None
    try:
        resultado = ai_service.analizar(pedido.tarea, indicacion, documentos, credenciales_de(pedido))
    except ai_service.ErrorDeIA as error:
        # 502: el servicio externo (Gemini o Claude) falló.
        raise HTTPException(status_code=502, detail=str(error))

    analisis_id = library.guardar_analisis(usuario["id"], pedido.tarea, indicacion, documentos, resultado)
    return library.obtener_analisis(usuario["id"], analisis_id)


@router.get("/api/ai/analyses")
def analisis_anteriores(usuario=Depends(usuario_actual)):
    return library.listar_analisis(usuario["id"])


@router.delete("/api/ai/analyses/{analisis_id}")
def borrar_analisis(analisis_id: int, usuario=Depends(usuario_actual)):
    try:
        library.borrar_analisis(usuario["id"], analisis_id)
    except library.NoEncontrado as error:
        raise HTTPException(status_code=404, detail=str(error))
    return {"borrado": analisis_id}
