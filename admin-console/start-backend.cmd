@echo off
setlocal
cd /d "%~dp0backend"
set PYTHONDONTWRITEBYTECODE=1

set "PYTHON=python"
if exist "%USERPROFILE%\.conda\envs\assistant\python.exe" set "PYTHON=%USERPROFILE%\.conda\envs\assistant\python.exe"
if exist "D:\anaconda3\envs\assistant\python.exe" set "PYTHON=D:\anaconda3\envs\assistant\python.exe"

echo [admin] starting backend with %PYTHON%
"%PYTHON%" run.py
