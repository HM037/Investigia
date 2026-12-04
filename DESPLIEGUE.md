# Cómo publicar InvestigIA en internet

InvestigIA es una aplicación de Python (FastAPI) con una base de datos SQLite.
Para publicarla se necesitan tres cosas:

1. El código en GitHub (repositorio HM037/investigia).
2. Un servicio que ejecute Python en internet.
3. Un disco que no se borre, para guardar la base de datos (`investigia.db`).

## Antes de publicar

- El archivo `.env` **nunca** se sube a GitHub (está en `.gitignore`). Las claves se escriben
  en el panel del servicio de alojamiento.
- La carpeta `backend/datos` tampoco se sube: el servidor empieza con una base de datos vacía.
  Cada persona crea su cuenta en la página «Entrar».
- Variables que hay que poner en el servidor:

| Variable | Valor | Para qué |
|---|---|---|
| `ENTORNO` | `produccion` | La cookie de la sesión solo viaja cifrada (https) y se desactiva la IA local. |
| `DATOS_DIR` | carpeta del disco, por ejemplo `/var/data` | Donde se guarda la base de datos. |
| `OPENALEX_API_KEY` | tu clave de OpenAlex | Para que las búsquedas no se agoten. |
| `CROSSREF_MAILTO` | tu correo (opcional) | Crossref responde más rápido. |

La clave de IA **no** va en el servidor: cada persona escribe la suya en la página «Asistente IA».

## Opción A: Render (recomendada)

El repositorio ya trae el archivo `render.yaml`, que le dice a Render cómo arrancar InvestigIA.

1. Crea una cuenta en https://render.com con tu cuenta de GitHub.
2. Elige **New** y luego **Blueprint**.
3. Conecta el repositorio `HM037/investigia`.
4. Render lee `render.yaml` y te pide los valores de `OPENALEX_API_KEY` y `CROSSREF_MAILTO`.
5. Confirma. Render instala todo y te da una dirección como `https://investigia.onrender.com`.

Costo aproximado: el plan Starter cuesta unos 7 USD al mes, más 0,25 USD por cada GB de disco.

Para probar gratis: en `render.yaml` cambia `plan: starter` por `plan: free` y borra el bloque `disk`.
Así InvestigIA se duerme tras 15 minutos sin uso y **se borran las cuentas y bibliotecas** cada vez
que se reinicia. Sirve solo para mostrarla.

## Opción B: otro servicio

Cualquier servicio que ejecute Python sirve (Railway, Fly.io, un servidor propio...). Datos para configurarlo:

- Carpeta del proyecto: `backend`
- Instalar: `pip install -r requirements.txt`
- Arrancar: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"`
  (también está en el archivo `backend/Procfile`)
- Comprobar que funciona: `/api/health`
- Versión de Python: 3.11 (archivo `backend/.python-version`)
- Disco persistente montado en la carpeta de `DATOS_DIR`.

## Después de publicar

1. Abre la dirección y entra en `/api/health`: debe decir «InvestigIA está funcionando».
2. Crea tu cuenta en «Entrar».
3. Haz una búsqueda, guarda una investigación y revisa «Mi biblioteca».
4. Reinicia el servicio desde el panel y comprueba que tu biblioteca sigue ahí
   (así confirmas que el disco funciona).

## Copias de seguridad

Toda la información está en un solo archivo: `investigia.db`, dentro de `DATOS_DIR`.
Descárgalo de vez en cuando desde el panel del servicio (en Render: pestaña «Shell» o «Disks»).

## Pendiente para más adelante

- Recuperar la contraseña por correo (hoy no se puede: si alguien la olvida, hay que crear otra cuenta).
- Pasar de SQLite a PostgreSQL si muchas personas usan InvestigIA al mismo tiempo.
