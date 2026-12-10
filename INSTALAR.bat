@echo off
setlocal
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto deps
py -3.11 -V >nul 2>&1
if not errorlevel 1 goto create
winget install --id Python.Python.3.11 -e --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto fail
:create
py -3.11 -m venv .venv
if errorlevel 1 goto fail
:deps
.venv\Scripts\python.exe -c "from PytorchWildlife.models import detection; import soundfile,librosa,rawpy; from PIL import ImageTk" >nul 2>&1
if not errorlevel 1 goto launch
.venv\Scripts\python.exe -m pip install torch==2.15.0+cpu torchvision==0.29.2+cpu --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install PytorchWildlife==1.3.1 Pillow==10.4.0 rawpy==0.28.0 soundfile==0.14.0 librosa==0.11.0
if errorlevel 1 goto fail
.venv\Scripts\python.exe -c "from PytorchWildlife.models import detection; import soundfile,librosa,rawpy; from PIL import ImageTk"
if errorlevel 1 goto fail
:launch
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0CREAR_ACCESO.ps1"
if errorlevel 1 goto fail
call ABRIR.bat
exit /b
:fail
echo Installation failed. If Python was just installed, close this window and retry.
pause
