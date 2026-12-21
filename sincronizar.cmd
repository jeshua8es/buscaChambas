@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   Sincronizacion Git (job-latam-finder)
echo ============================================================
echo.

git remote get-url origin >nul 2>&1
if errorlevel 1 (
    echo ERROR: No hay repositorio remoto 'origin' configurado.
    echo Configuralo una vez con:
    echo   git remote add origin https://github.com/TU_USUARIO/TU_REPO.git
    echo   git push -u origin main
    exit /b 1
)

echo [1/3] Revisando cambios locales...
for /f "delims=" %%i in ('git status --porcelain') do set HAS_CHANGES=1

if defined HAS_CHANGES (
    git status -s
    echo.
    set /p MSG="Mensaje del commit (Enter para 'sync: actualizar cambios'): "
    if "%MSG%"=="" set MSG=sync: actualizar cambios
    git add -A
    git commit -m "%MSG%"
    if errorlevel 1 (
        echo ERROR al crear el commit.
        exit /b 1
    )
) else (
    echo No hay cambios locales pendientes por guardar.
)

echo.
echo [2/3] Trayendo cambios del otro equipo (git pull --rebase)...
git pull --rebase origin main
if errorlevel 1 (
    echo.
    echo Hubo un conflicto al traer cambios. Resuelvelo y ejecuta:
    echo   git rebase --continue
    exit /b 1
)

echo.
echo [3/3] Subiendo cambios a Git (git push)...
git push -u origin main
if errorlevel 1 (
    echo ERROR al subir cambios. Verifica tu sesion de Git/GitHub.
    exit /b 1
)

echo.
echo Listo! Repositorio sincronizado al 100%%.
exit /b 0
