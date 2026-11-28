@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if not exist "build\" mkdir "build"
if not exist "app\" mkdir "app"

set "FTL_BUILD_PYTHON="
call :find_python python
if not defined FTL_BUILD_PYTHON (
    for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*" "%USERPROFILE%\AppData\Local\Python\pythoncore-*") do (
        if not defined FTL_BUILD_PYTHON call :find_python "%%~fD\python.exe"
    )
)
if not defined FTL_BUILD_PYTHON (
    echo Build failed: no Python installation with PyInstaller was found. 1>&2
    echo Install Pillow and PyInstaller in your Python environment, then retry. 1>&2
    exit /b 1
)

"%FTL_BUILD_PYTHON%" -m PyInstaller --noconfirm --onefile --windowed ^
    --name FTLSaveManager --paths . --specpath build ^
    --icon "%~dp0assets\ftl-save-manager.ico" ^
    --add-data "%~dp0assets\ftl-save-manager.ico:assets" ^
    --workpath build\work --distpath build\dist ^
    src\__main__.py
if errorlevel 1 exit /b 1

xcopy "assets\images\*" "app\images\" /E /I /Y >nul
if errorlevel 1 (
    echo Build failed: could not copy fallback images into app\images. 1>&2
    exit /b 1
)

move /Y "build\dist\FTLSaveManager.exe" "app\FTLSaveManager.exe" >nul
if errorlevel 1 (
    echo Build failed: could not replace app\FTLSaveManager.exe. Close FTL Save Manager if it is running. 1>&2
    exit /b 1
)

echo Built app\FTLSaveManager.exe
exit /b 0

:find_python
"%~1" -c "import PyInstaller" >nul 2>&1
if not errorlevel 1 set "FTL_BUILD_PYTHON=%~1"
exit /b 0
