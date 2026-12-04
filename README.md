# InvestigIA

Plataforma web accesible para buscar y organizar investigaciones académicas.

Versión 0.8:

- Cuentas de usuario: cada persona tiene su propia biblioteca, colecciones y análisis.

- Búsqueda en cinco fuentes: OpenAlex, Crossref, ERIC, PubMed y Semantic Scholar.
- Biblioteca personal con colecciones.
- Referencias en APA 7, que se pueden descargar para Word.
- Asistente de inteligencia artificial opcional (Gemini o Claude) para analizar lo guardado,
  con el servicio y la clave de cada persona.

Para publicarla en internet, lee [DESPLIEGUE.md](DESPLIEGUE.md).

## Cómo encender el servidor

1. Abre la carpeta `backend`.
2. Ejecuta el archivo `iniciar.bat` (Intro sobre él).
3. La primera vez crea el entorno virtual e instala las librerías. Tarda unos minutos.
4. Abre en el navegador: http://127.0.0.1:8000
5. Para apagar el servidor, pulsa Control+C en la ventana de comandos.

## Claves (archivo .env)

En la carpeta `backend`, copia `.env.example` con el nombre `.env` y completa lo que necesites.
Después, reinicia el servidor.

- `OPENALEX_API_KEY`: clave gratuita de https://openalex.org/settings/api (recomendada).
- `CROSSREF_MAILTO`: tu correo; Crossref responde más rápido (opcional).
- `NCBI_API_KEY`: clave gratuita de NCBI para PubMed (opcional).
- `SEMANTIC_SCHOLAR_API_KEY`: clave gratuita de Semantic Scholar (sin ella casi nunca responde).
- `IA_PROVEEDOR`, `GEMINI_API_KEY`, `GEMINI_MODELO`, `ANTHROPIC_API_KEY`, `CLAUDE_MODELO`,
  `IA_COMPATIBLE_URL`, `IA_COMPATIBLE_API_KEY`, `IA_COMPATIBLE_MODELO`:
  configuración de IA de respaldo del servidor (opcional; ver abajo).
- `PERMITIR_IA_LOCAL`: `si` o `no`. Permite usar Ollama o LM Studio. Pon `no` si publicas InvestigIA en internet.

## Clave de inteligencia artificial

Cada persona usa su propio servicio de IA:

- Gemini (Google) o Claude (Anthropic).
- Cualquier servicio compatible con la API de OpenAI: OpenAI, DeepSeek, Mistral, Groq, OpenRouter
  u otro que escribas a mano. También programas en tu computadora, como Ollama o LM Studio, que no necesitan clave.

Pasos:

1. Entra en la página «Asistente IA» y busca la sección «Tu clave de inteligencia artificial».
2. Elige el servicio. Si es compatible con OpenAI, elige cuál en la lista o escribe su dirección (suele terminar en /v1).
3. Pega la clave y pulsa «Guardar y probar la clave».
4. La prueba trae la lista de modelos del servicio y no gasta cuota. Elige uno en «Modelos disponibles».

Por seguridad, las direcciones deben empezar con https://, salvo los programas en esta computadora,
y no se aceptan direcciones de redes internas.

La clave se guarda solo en el navegador (y solo hasta cerrarlo, salvo que marques «Recordar»).
Viaja al servidor dentro de cada pedido de análisis, se usa en ese momento y no se guarda
en la base de datos. Si la persona no pone clave, se usa la del archivo `.env`, si existe.
Sin ninguna clave, el asistente queda desactivado y el resto funciona igual.

## Páginas y direcciones

| Dirección | Qué hace |
|---|---|
| `/` | Página del buscador |
| `/entrar` | Página para entrar o crear una cuenta |
| `/biblioteca` | Página de la biblioteca personal (necesita cuenta) |
| `/asistente` | Página del asistente de IA |
| `/api/health` | Comprueba que el servidor funciona |
| `/api/search?q=braille&fuentes=openalex,eric` | Busca investigaciones |
| `/api/library` | Investigaciones guardadas |
| `/api/collections` | Colecciones |
| `/api/library/referencias?formato=rtf` | Descarga las referencias APA (rtf o txt) |
| `/api/auth/registro`, `/api/auth/entrar`, `/api/auth/salir` | Crear cuenta, entrar y salir (POST) |
| `/api/auth/yo` | Dice quién ha entrado |
| `/api/ai/estado` | Servicios de IA disponibles y si el servidor tiene clave propia |
| `/api/ai/probar` | Comprueba una clave de IA sin gastar cuota (POST) |
| `/api/ai/analyze` | Analiza investigaciones guardadas (POST) |
| `/api/ai/analyses` | Análisis anteriores |
| `/docs` | Documentación automática de la API |

## Estructura

- `backend/app/main.py`: crea la aplicación, la búsqueda y las páginas.
- `backend/app/api/auth.py`: rutas de cuentas, y la función que averigua quién hace cada pedido.
- `backend/app/api/library.py`: rutas de la biblioteca y las colecciones.
- `backend/app/api/ai.py`: rutas del asistente de IA.
- `backend/app/connectors/`: un conector por fuente (`openalex.py`, `crossref.py`, `eric.py`, `pubmed.py`, `semantic_scholar.py`) y `base.py` con lo común.
- `backend/app/services/search_engine.py`: consulta las fuentes al mismo tiempo y une los resultados.
- `backend/app/services/deduplication.py`: detecta trabajos repetidos (DOI, o título y año).
- `backend/app/services/auth.py`: cuentas, contraseñas cifradas con scrypt, sesiones y límite de intentos.
- `backend/app/services/library.py`: guardar, quitar y organizar en colecciones (siempre de la persona que entró).
- `backend/app/services/apa.py`: arma las referencias APA 7 y los archivos de descarga.
- `backend/app/services/ai_service.py`: asistente de IA. Prepara el pedido y comprueba que cada punto cite un documento real.
- `backend/app/services/ia_proveedores.py`: conexión con cada servicio de IA (Gemini, Claude y cualquiera compatible con OpenAI).
- `backend/app/database/conexion.py`: base de datos SQLite y sus tablas.
- `backend/app/static/`: páginas (`index.html`, `biblioteca.html`, `asistente.html`, `entrar.html`), estilos (`estilos.css`) y funciones compartidas (`comun.js`).
- `backend/datos/investigia.db`: cuentas y bibliotecas. Se crea sola y no se sube a GitHub.
- `backend/Procfile`, `backend/.python-version` y `render.yaml`: datos para publicar en internet.
- `DESPLIEGUE.md`: guía para publicar InvestigIA.
- `.gitignore`: archivos que nunca deben subirse a GitHub (entorno virtual, claves y datos).
