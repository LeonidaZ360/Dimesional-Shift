@echo off
TITLE Dimensional Shift - Server & Frontend Launcher

:: ---------------------------------------------------------------
:: OPTIONAL: set PROJECT_DIR manually if your frontend folder is
:: somewhere unusual, e.g.  set "PROJECT_DIR=D:\Projects\frontend"
:: Leave empty to auto-detect.
:: ---------------------------------------------------------------
set "PROJECT_DIR="

:: ---- Locate project root (folder containing package.json) ----
set "ROOT="
if defined PROJECT_DIR if exist "%PROJECT_DIR%\package.json" set "ROOT=%PROJECT_DIR%"
:: 1. "frontend" folder sitting next to this script (e.g. both on the Desktop)
if not defined ROOT if exist "%~dp0frontend\package.json" for %%I in ("%~dp0frontend") do set "ROOT=%%~fI"
:: 2. This script is inside the project, or in a subfolder of it
if not defined ROOT if exist "%~dp0package.json" for %%I in ("%~dp0.") do set "ROOT=%%~fI"
if not defined ROOT if exist "%~dp0..\package.json" for %%I in ("%~dp0..") do set "ROOT=%%~fI"
:: 3. "frontend" folder on the current user's Desktop
if not defined ROOT if exist "%USERPROFILE%\Desktop\frontend\package.json" set "ROOT=%USERPROFILE%\Desktop\frontend"

if not defined ROOT (
    echo [ERROR] Could not find the frontend project ^(a folder containing package.json^).
    echo         Put this script next to the "frontend" folder, or set PROJECT_DIR at the top of this file.
    pause
    exit /b 1
)

:: ---- Locate the other two launchers ----
set "SERVER_BAT=%ROOT%\launcher\server_start.bat"
set "FRONTEND_BAT=%ROOT%\launcher\frontend_start.bat"

if not exist "%SERVER_BAT%" (
    echo [ERROR] Not found: %SERVER_BAT%
    pause
    exit /b 1
)
if not exist "%FRONTEND_BAT%" (
    echo [ERROR] Not found: %FRONTEND_BAT%
    pause
    exit /b 1
)

echo ===================================================
echo           Starting Dimensional Shift System
echo ===================================================
echo Project root: %ROOT%
echo.

:: ---- Prepare environment ----
echo Preparing environment...

set "ENV_FILE=%ROOT%\.env"
set "IP="

for /f "usebackq" %%a in (`powershell -NoProfile -Command "(Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -ne $null } | Select-Object -First 1).IPv4Address.IPAddress"`) do set "IP=%%a"

if not defined IP (
    echo Could not detect IP. Are you connected to a network?
    pause
    exit /b 1
)

>"%ENV_FILE%" echo VITE_API_URL=http://%IP%:8000
echo Wrote VITE_API_URL=http://%IP%:8000 to %ENV_FILE%

timeout /t 2 >nul

echo.
echo ===================================================
echo Starting backend
echo ===================================================
echo.

start "Dimensional Shift Backend" /d "%ROOT%" cmd /k call "%SERVER_BAT%"

timeout /t 8 >nul

echo ===================================================
echo Starting frontend
echo ===================================================
echo.

start "Dimensional Shift Frontend" /d "%ROOT%" cmd /k call "%FRONTEND_BAT%"

echo.
echo ===================================================
echo Both servers are launching in separate windows!
echo  - Backend API: http://%IP%:8000
echo  - Frontend UI: http://localhost:5173
echo ===================================================
echo.
timeout /t 5 >nul
PAUSE
