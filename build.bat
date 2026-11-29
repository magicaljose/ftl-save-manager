@echo off
setlocal
cd /d "%~dp0" || exit /b 1

set "FTL_BUILD_VENV=.venv-windows"
set "FTL_BUILD_PYTHON=%FTL_BUILD_VENV%\Scripts\python.exe"

if exist "%FTL_BUILD_PYTHON%" goto build

py -3 -c "import tkinter, venv" >nul 2>&1
if not errorlevel 1 (
    py -3 -m venv "%FTL_BUILD_VENV%" || goto failed
    goto build
)

python -c "import tkinter, venv" >nul 2>&1
if not errorlevel 1 (
    python -m venv "%FTL_BUILD_VENV%" || goto failed
    goto build
)

echo Install Python 3 for Windows with Tcl/Tk and pip, then run build.bat again. 1>&2
exit /b 1

:build
"%FTL_BUILD_PYTHON%" -m pip install -r requirements-build.txt || goto failed
"%FTL_BUILD_PYTHON%" build_app.py || goto failed
echo Built "%CD%\dist\FTLSaveManager\FTLSaveManager.exe"
exit /b 0

:failed
echo Build failed. See the error above. 1>&2
exit /b 1
