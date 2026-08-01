@echo off
title Servidor control remoto - Dictado / Imagen a Codigo
cd /d "%~dp0"
"%~dp0venv\Scripts\python.exe" "%~dp0servidor.py"
echo.
echo (El servidor se cerro. Pulsa una tecla para salir.)
pause >nul
