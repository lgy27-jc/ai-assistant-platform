@echo off
setlocal
cd /d "%~dp0"

set "PYTHON=python"
if exist "%USERPROFILE%\.conda\envs\assistant\python.exe" set "PYTHON=%USERPROFILE%\.conda\envs\assistant\python.exe"
if exist "D:\anaconda3\envs\assistant\python.exe" set "PYTHON=D:\anaconda3\envs\assistant\python.exe"

echo [start] Launching all four services. Press Ctrl+C in the python window to stop them.
"%PYTHON%" -m scripts.start_all
pause
