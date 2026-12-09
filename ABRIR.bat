@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
 echo No se encuentra el entorno existente.
 pause
 exit /b 1
)
start "WildSift" ".venv\Scripts\pythonw.exe" "%~dp0wildsift.py"
