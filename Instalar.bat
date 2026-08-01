@echo off
title Instalar Dictado Whisper - skycode-ia.com
cd /d "%~dp0"

echo ============================================================
echo  Instalacion - Dictado por voz local (Whisper)
echo  Oscar Adan Martinez Duran Canela - skycode-ia.com
echo ============================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo [ERROR] No se encontro Python en el PATH.
  echo Instala Python 3.10+ desde https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist "venv\Scripts\python.exe" (
  echo Creando entorno virtual...
  python -m venv venv
  if errorlevel 1 (
    echo [ERROR] No se pudo crear venv.
    pause
    exit /b 1
  )
)

echo Instalando dependencias...
"%~dp0venv\Scripts\python.exe" -m pip install --upgrade pip
"%~dp0venv\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
  echo [ERROR] Fallo pip install.
  pause
  exit /b 1
)

if not exist "config.json" (
  copy /Y "config.example.json" "config.json" >nul
  echo Creado config.json desde config.example.json
)

echo.
echo Listo. Siguiente paso recomendado:
echo   1) Elegir-Microfono.bat
echo   2) Dictado.bat
echo.
pause
