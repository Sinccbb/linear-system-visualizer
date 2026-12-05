@echo off
cd /d "%~dp0"
if not exist "venv\Scripts\pythonw.exe" (
    echo Virtual environment not found. Running setup.bat first...
    call setup.bat
)
start "" wscript.exe "%~dp0launch_silent.vbs"
