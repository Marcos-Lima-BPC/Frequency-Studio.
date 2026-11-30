@echo off
setlocal
cd /d "%~dp0"
title Frequency Studio - Instalacao
if exist ".venv\Scripts\python.exe" goto deps
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -m venv .venv
) else (
    python -m venv .venv
)
if errorlevel 1 goto nopython
:deps
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" studio.py
if errorlevel 1 goto failed
exit /b 0
:nopython
echo Instale Python 3.11 ou superior pelo python.org e marque Add Python to PATH.
echo Depois execute este arquivo novamente.
pause
exit /b 1
:failed
echo Ocorreu um erro. Confira a mensagem acima e a conexao com a internet.
pause
exit /b 1
