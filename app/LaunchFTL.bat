@echo off

REM Launch FTL Save Manager
start "" /d "%~dp0." "%~dp0FTLSaveManager.exe" || exit /b 1

REM Allow the manager time to initialize
timeout /t 1 >nul

REM Launch FTL through GOG Galaxy
start "" "C:\Program Files (x86)\GOG Galaxy\GalaxyClient.exe" /command=runGame /gameId=1207659102 /path="D:\GoGLibrary\FTL Advanced Edition"
