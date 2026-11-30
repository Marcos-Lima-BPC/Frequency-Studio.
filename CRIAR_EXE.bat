@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
if errorlevel 1 goto fail
if not exist "bin\ffmpeg.exe" goto media
if not exist "bin\ffprobe.exe" goto media
if not exist "bin\LICENSE-FFMPEG.txt" goto media
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed --name FrequencyStudio --add-data "resources;resources" --add-binary "bin\ffmpeg.exe;bin" --add-binary "bin\ffprobe.exe;bin" --add-data "bin\LICENSE-FFMPEG.txt;bin" main.py
if errorlevel 1 goto fail
echo Pronto. Mantenha toda a pasta dist\FrequencyStudio junta.
pause
exit /b 0
:media
echo Adicione os executaveis e os avisos da mesma distribuicao a bin. Consulte o README.
pause
exit /b 1
:fail
echo Falha na compilacao.
pause
exit /b 1
