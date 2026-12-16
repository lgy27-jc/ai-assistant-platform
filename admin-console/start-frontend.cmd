@echo off
setlocal
cd /d "%~dp0frontend"

if not exist "node_modules" (
  echo [admin] installing frontend dependencies...
  call npm install --no-audit --no-fund
)

echo [admin] starting frontend at http://127.0.0.1:5174
call npm run dev
