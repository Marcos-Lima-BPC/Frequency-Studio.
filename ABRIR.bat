@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    call INSTALAR_E_ABRIR.bat
    exit /b
)
start "Frequency Studio" ".venv\Scripts\pythonw.exe" "%~dp0main.py"
