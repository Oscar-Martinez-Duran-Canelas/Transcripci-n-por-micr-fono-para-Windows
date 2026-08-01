@echo off
title Elegir microfono - skycode-ia.com
cd /d "%~dp0"
if not exist "%~dp0venv\Scripts\python.exe" (
  echo Ejecuta primero Instalar.bat
  pause
  exit /b 1
)
"%~dp0venv\Scripts\python.exe" "%~dp0list_mics.py"
echo.
pause
