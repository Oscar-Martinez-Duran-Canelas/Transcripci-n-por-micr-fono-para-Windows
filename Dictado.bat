@echo off
title Dictado por voz - skycode-ia.com
cd /d "%~dp0"
if not exist "%~dp0venv\Scripts\python.exe" (
  echo Ejecuta primero Instalar.bat
  pause
  exit /b 1
)
"%~dp0venv\Scripts\python.exe" "%~dp0dictado.py" %*
echo.
echo (El dictado se cerro. Pulsa una tecla para salir.)
pause >nul
