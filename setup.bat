@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo  SysGebra - Universal Linear System Workbench Setup
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python is not found on PATH. Please install Python 3.10+ and try again.
    pause
    exit /b 1
)

python --version

if not exist "venv\Scripts\python.exe" (
    echo [1/4] Creating local virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [1/4] Virtual environment already exists.
)

echo [2/4] Upgrading pip and installing dependencies...
call "venv\Scripts\python.exe" -m pip install --upgrade pip
call "venv\Scripts\pip.exe" install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Dependency installation failed.
    pause
    exit /b 1
)

echo [3/4] Generating application icon...
call "venv\Scripts\python.exe" -m sysgebra.generate_icon

echo [4/4] Verifying core imports...
call "venv\Scripts\python.exe" -c "import sympy, scipy, numpy, matplotlib, fastapi, uvicorn, webview, PIL; print('All SysGebra dependencies verified successfully!')"
if errorlevel 1 (
    echo [ERROR] Import verification failed.
    pause
    exit /b 1
)

echo.
echo Setup complete! Double-click run.bat or launch_silent.vbs to start SysGebra.
pause
