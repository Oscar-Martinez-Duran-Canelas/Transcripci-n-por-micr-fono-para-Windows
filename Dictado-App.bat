@echo off
title Dictado + Imagen a Codigo - skycode-ia.com
cd /d "%~dp0"
if not exist "%~dp0venv\Scripts\python.exe" (
  echo Ejecuta primero Instalar.bat
  pause
  exit /b 1
)
"%~dp0venv\Scripts\python.exe" "%~dp0dictado_app.py" %*
echo.
echo (La app se cerro. Pulsa una tecla para salir.)
pause >nul
