@echo off
TITLE Dimensional Shift - Server Launcher

echo ===================================================
echo           Starting Server
echo ===================================================
echo.

:: Project root = parent of the folder this script lives in (<project>\launcher\)
for %%I in ("%~dp0..") do set "ROOT=%%~fI"

cd /d "%ROOT%"

:: 1. Launch FastAPI Backend (Conda nerfstudio env + Uvicorn)
echo [1/2] Launching FastAPI Backend

call conda activate nerfstudio
if errorlevel 1 (
    echo [ERROR] Could not activate the "nerfstudio" conda environment.
    echo         Make sure conda is installed and the environment exists.
    pause
    exit /b 1
)

:: Locate Visual Studio's vcvarsall.bat (any edition/year) using vswhere
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
set "VSPATH="

if exist "%VSWHERE%" (
    for /f "usebackq delims=" %%i in (`"%VSWHERE%" -latest -products * -property installationPath`) do set "VSPATH=%%i"
)

if defined VSPATH (
    call "%VSPATH%\VC\Auxiliary\Build\vcvarsall.bat" x64
) else (
    echo [WARNING] Visual Studio not found - skipping vcvarsall. CUDA/C++ builds may fail.
)

uvicorn api:app --host 0.0.0.0 --port 8000 --reload

PAUSE
