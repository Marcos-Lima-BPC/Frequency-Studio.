@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
set "PATH=%~dp0bin;%PATH%"
where ffmpeg.exe >nul 2>nul
if errorlevel 1 goto media
where ffprobe.exe >nul 2>nul
if errorlevel 1 goto media
".venv\Scripts\python.exe" main.py
if errorlevel 1 goto fail
exit /b 0
:media
echo Instale FFmpeg e FFprobe ou coloque ambos na pasta bin. Consulte o LEIA-ME.
pause
exit /b 1
:fail
echo Falha na instalacao ou abertura. Instale Python 3.12 x64 com o launcher py.
pause
exit /b 1
