# Rutas de cuentas
# ----------------
#   POST /api/auth/registro   crea una cuenta y entra
#   POST /api/auth/entrar     entra con correo y contraseña
#   POST /api/auth/salir      cierra la sesión
#   GET  /api/auth/yo         dice quién ha entrado (o null)
#
# También define "usuario_actual", que las demás rutas usan para saber
# quién hace cada pedido. Si nadie ha entrado, responde con error 401.

import os

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.services import auth

router = APIRouter()

COOKIE = "investigia_sesion"


def cookie_segura():
    """En internet (https) la cookie solo debe viajar cifrada."""
    return os.getenv("ENTORNO", "").strip().lower() == "produccion"


def poner_cookie(respuesta, token):
    respuesta.set_cookie(
        COOKIE, token,
        max_age=auth.DIAS_DE_SESION * 24 * 60 * 60,
        httponly=True,        # el JavaScript de la página no puede leerla
        samesite="lax",       # otras páginas no pueden usarla para actuar en tu nombre
        secure=cookie_segura(),
        path="/",
    )


def usuario_opcional(request: Request):
    return auth.usuario_de_token(request.cookies.get(COOKIE))


def usuario_actual(request: Request):
    usuario = usuario_opcional(request)
    if not usuario:
        # 401 significa "no has entrado".
        raise HTTPException(status_code=401, detail="Para usar tu biblioteca, entra con tu cuenta.")
    return usuario


class Registro(BaseModel):
    nombre: str = Field(max_length=100)
    correo: str = Field(max_length=200)
    clave: str = Field(max_length=200)


class Entrada(BaseModel):
    correo: str = Field(max_length=200)
    clave: str = Field(max_length=200)


@router.post("/api/auth/registro")
def registrarse(datos: Registro, respuesta: Response):
    try:
        usuario, token = auth.registrar(datos.nombre, datos.correo, datos.clave)
    except auth.ErrorDeCuenta as error:
        raise HTTPException(status_code=400, detail=str(error))
    poner_cookie(respuesta, token)
    return {"usuario": usuario}


@router.post("/api/auth/entrar")
def entrar(datos: Entrada, request: Request, respuesta: Response):
    ip = request.client.host if request.client else ""
    try:
        usuario, token = auth.entrar(datos.correo, datos.clave, ip)
    except auth.ErrorDeCuenta as error:
        raise HTTPException(status_code=400, detail=str(error))
    poner_cookie(respuesta, token)
    return {"usuario": usuario}


@router.post("/api/auth/salir")
def salir(request: Request, respuesta: Response):
    auth.salir(request.cookies.get(COOKIE))
    respuesta.delete_cookie(COOKIE, path="/")
    return {"salio": True}


@router.get("/api/auth/yo")
def quien_soy(request: Request):
    return {"usuario": usuario_opcional(request)}
