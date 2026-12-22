@echo off
setlocal
cd /d "%~dp0"
set "PY=.ar-venv\Scripts\python.exe"
if exist "%PY%" goto deps
py -3.13 -m venv .ar-venv || py -3.12 -m venv .ar-venv || python -m venv .ar-venv || goto fail
:deps
"%PY%" -c "import tkinter,numpy,mutagen,win32crypt; from PIL import ImageTk; from reportlab.graphics.barcode import qrencoder" >nul 2>&1 || "%PY%" -m pip install "numpy>=2" "mutagen>=1.47" "reportlab>=4,<5" "pywin32>=308" "pillow>=10" || goto fail
if /I "%~1"=="build" goto build
"%PY%" -m src.studio || goto fail
exit /b 0
:build
"%PY%" -m pip install "pyinstaller>=6.11" || goto fail
"%PY%" -m PyInstaller --clean --noconfirm --onefile --windowed --name ArtistRadio launch_studio.py || goto fail
echo Built dist\ArtistRadio.exe
exit /b 0
:fail
echo Check Python 3.13 with Tcl/Tk, pip and network access.
pause
exit /b 1
