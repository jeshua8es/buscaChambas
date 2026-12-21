@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   Instalacion de job-latam-finder en este equipo
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creando entorno virtual .venv...
    where py >nul 2>&1
    if %errorlevel%==0 (
        py -3 -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 (
        echo ERROR: No se pudo crear .venv. Verifica que Python 3.11+ este instalado.
        exit /b 1
    )
) else (
    echo [1/4] Entorno virtual .venv ya existe.
)

echo [2/4] Instalando dependencias de requirements.txt...
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Fallo la instalacion de dependencias.
    exit /b 1
)

echo [3/4] Instalando navegador Chromium de Playwright...
.venv\Scripts\python.exe -m playwright install chromium
if errorlevel 1 (
    echo ADVERTENCIA: No se pudo instalar Chromium de Playwright automaticamente.
)

if not exist "fase2_autofill\profile_data.json" (
    if exist "fase2_autofill\profile_data.example.json" (
        copy /Y "fase2_autofill\profile_data.example.json" "fase2_autofill\profile_data.json" >nul
        echo [4/4] Creado fase2_autofill\profile_data.json desde la plantilla. Editalo con tus datos.
    )
) else (
    echo [4/4] fase2_autofill\profile_data.json ya existe.
)

if not exist "..\career-ops" (
    echo.
    echo [Opcional] Clonando career-ops junto a job-latam-finder para plantillas de CV...
    git clone https://github.com/career-ops-hq/career-ops.git "..\career-ops"
)

echo.
echo Instalacion completa. Ejecuta iniciar.cmd para arrancar la aplicacion.
exit /b 0
