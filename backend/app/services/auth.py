# Cuentas de usuario
# ------------------
# Crear cuentas, entrar, salir y reconocer a la persona en cada pedido.
#
# Seguridad:
#   - La contraseña nunca se guarda. Guardamos una "huella" hecha con scrypt,
#     un método lento a propósito para que adivinar contraseñas cueste mucho.
#   - Al entrar, se crea un código de sesión al azar que viaja en una cookie.
#     En la base guardamos la huella de ese código, no el código.
#   - Si alguien se equivoca muchas veces seguidas, se bloquea por 15 minutos.

import base64
import hashlib
import hmac
import re
import secrets
import time
from datetime import datetime, timedelta

from app.database.conexion import abrir

DIAS_DE_SESION = 30
MINIMO_CLAVE = 8
MAXIMO_INTENTOS = 5
MINUTOS_BLOQUEO = 15

CORREO_VALIDO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Parámetros de scrypt: costo (n), tamaño de bloque (r) y paralelismo (p).
N, R, P = 2 ** 14, 8, 1


class ErrorDeCuenta(Exception):
    """Error con un mensaje pensado para la persona usuaria."""


# ---------- Contraseñas ----------

def huella_de_clave(clave):
    sal = secrets.token_bytes(16)
    huella = hashlib.scrypt(clave.encode("utf-8"), salt=sal, n=N, r=R, p=P, dklen=64)
    a_texto = lambda b: base64.b64encode(b).decode("ascii")  # noqa: E731
    return f"scrypt${N}${R}${P}${a_texto(sal)}${a_texto(huella)}"


def clave_correcta(clave, guardada):
    try:
        _, n, r, p, sal, huella = guardada.split("$")
        calculada = hashlib.scrypt(clave.encode("utf-8"), salt=base64.b64decode(sal),
                                   n=int(n), r=int(r), p=int(p), dklen=64)
        # compare_digest compara sin dar pistas por el tiempo que tarda.
        return hmac.compare_digest(calculada, base64.b64decode(huella))
    except (ValueError, TypeError):
        return False


# ---------- Límite de intentos ----------

_intentos_fallidos = {}  # clave (correo e IP) -> lista de momentos


def revisar_bloqueo(llave):
    ahora = time.time()
    recientes = [t for t in _intentos_fallidos.get(llave, []) if ahora - t < MINUTOS_BLOQUEO * 60]
    _intentos_fallidos[llave] = recientes
    if len(recientes) >= MAXIMO_INTENTOS:
        raise ErrorDeCuenta(f"Demasiados intentos seguidos. Espera {MINUTOS_BLOQUEO} minutos e inténtalo de nuevo.")


def anotar_fallo(llave):
    _intentos_fallidos.setdefault(llave, []).append(time.time())


# ---------- Sesiones ----------

def huella_de_token(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def crear_sesion(base, usuario_id):
    token = secrets.token_urlsafe(32)
    expira = (datetime.now() + timedelta(days=DIAS_DE_SESION)).strftime("%Y-%m-%d %H:%M:%S")
    base.execute("INSERT INTO sesiones (token_hash, usuario_id, expira_en) VALUES (?, ?, ?)",
                 (huella_de_token(token), usuario_id, expira))
    # De paso, borramos las sesiones vencidas.
    base.execute("DELETE FROM sesiones WHERE expira_en < datetime('now', 'localtime')")
    return token


def publico(fila):
    return {"id": fila["id"], "nombre": fila["nombre"], "correo": fila["correo"]}


# ---------- Acciones ----------

def registrar(nombre, correo, clave):
    """Crea la cuenta y abre una sesión. Devuelve (usuario, token)."""
    nombre = " ".join((nombre or "").split())
    correo = (correo or "").strip().lower()
    if not nombre:
        raise ErrorDeCuenta("Escribe tu nombre.")
    if not CORREO_VALIDO.match(correo):
        raise ErrorDeCuenta("Escribe un correo válido, por ejemplo nombre@correo.com.")
    if len(clave or "") < MINIMO_CLAVE:
        raise ErrorDeCuenta(f"La contraseña debe tener al menos {MINIMO_CLAVE} caracteres.")
    with abrir() as base:
        if base.execute("SELECT 1 FROM usuarios WHERE correo = ?", (correo,)).fetchone():
            raise ErrorDeCuenta("Ya existe una cuenta con ese correo. Usa «Entrar».")
        cursor = base.execute("INSERT INTO usuarios (correo, nombre, clave_hash) VALUES (?, ?, ?)",
                              (correo, nombre, huella_de_clave(clave)))
        usuario_id = cursor.lastrowid
        # La primera cuenta se queda con los datos guardados antes de que existieran cuentas.
        if base.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 1:
            for tabla in ("investigaciones", "colecciones", "analisis_ia"):
                base.execute(f"UPDATE {tabla} SET usuario_id = ? WHERE usuario_id IS NULL", (usuario_id,))
        token = crear_sesion(base, usuario_id)
        fila = base.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
    return publico(fila), token


def entrar(correo, clave, ip=""):
    """Comprueba correo y contraseña. Devuelve (usuario, token)."""
    correo = (correo or "").strip().lower()
    llave = f"{correo}|{ip}"
    revisar_bloqueo(llave)
    with abrir() as base:
        fila = base.execute("SELECT * FROM usuarios WHERE correo = ?", (correo,)).fetchone()
        if not fila or not clave_correcta(clave or "", fila["clave_hash"]):
            anotar_fallo(llave)
            # Mismo mensaje en ambos casos: así no se revela qué correos tienen cuenta.
            raise ErrorDeCuenta("El correo o la contraseña no son correctos.")
        token = crear_sesion(base, fila["id"])
    _intentos_fallidos.pop(llave, None)
    return publico(fila), token


def usuario_de_token(token):
    """Devuelve la persona dueña de la sesión, o None si no hay sesión válida."""
    if not token:
        return None
    with abrir() as base:
        fila = base.execute(
            """SELECT u.* FROM sesiones s JOIN usuarios u ON u.id = s.usuario_id
               WHERE s.token_hash = ? AND s.expira_en > datetime('now', 'localtime')""",
            (huella_de_token(token),),
        ).fetchone()
    return publico(fila) if fila else None


def salir(token):
    if token:
        with abrir() as base:
            base.execute("DELETE FROM sesiones WHERE token_hash = ?", (huella_de_token(token),))
