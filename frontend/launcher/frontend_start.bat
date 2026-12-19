@echo off
TITLE Dimensional Shift - Frontend Launcher

echo ===================================================
echo           Starting Site
echo ===================================================
echo.

:: Project root = parent of the folder this script lives in (<project>\launcher\)
for %%I in ("%~dp0..") do set "ROOT=%%~fI"

:: Launch React Frontend (Vite)
echo [2/2] Launching React Frontend...

if exist "%ROOT%\package.json" (
    cd /d "%ROOT%"
    call npm run dev -- --host
) else (
    echo [ERROR] Could not find package.json in "%ROOT%"
    echo         This script must be inside the "launcher" folder of the frontend project.
)

PAUSE
