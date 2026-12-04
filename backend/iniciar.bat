@echo off
cd /d "%~dp0"

rem Si no existe el archivo .env, lo creamos copiando la plantilla .env.example.
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo Se creo el archivo .env a partir de .env.example.
)

if not exist ".venv\Scripts\python.exe" (
    echo Creando el entorno virtual...
    py -m venv .venv
    if errorlevel 1 goto error
    echo Instalando FastAPI. Espera uno o dos minutos...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto error
)

echo.
echo Iniciando InvestigIA.
echo Abre en el navegador: http://127.0.0.1:8000
echo Para apagar el servidor, pulsa Control mas C.
echo.
".venv\Scripts\fastapi.exe" dev app\main.py
goto fin

:error
echo.
echo Ocurrio un error. Copia el texto de arriba y enviaselo a Claude.
pause

:fin
