@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Execute INSTALAR_E_ABRIR.bat primeiro.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install pyinstaller
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed --name FrequencyStudio --collect-all imageio_ffmpeg studio.py
if errorlevel 1 goto failed
echo Pronto: dist\FrequencyStudio\FrequencyStudio.exe
 echo Mantenha toda a pasta FrequencyStudio junta.
pause
exit /b 0
:failed
echo Falha na compilacao. Veja os detalhes acima.
pause
exit /b 1
