@echo off
setlocal
cd /d "%~dp0frontend"

rem Force npm cache to user-writable dir (global cache may point to a locked D:/ path).
set "NPM_CACHE=%USERPROFILE%\.npm-cache"
if not exist "%NPM_CACHE%" mkdir "%NPM_CACHE%"

if not exist "node_modules\.bin\vite" (
  echo [admin] installing frontend dependencies...
  call npm install --cache "%NPM_CACHE%" --no-audit --no-fund
  if errorlevel 1 (
    echo [admin] npm install failed. See error above.
    exit /b 1
  )
)

rem npm 11 skip-scripts may omit esbuild postinstall; ensure the win32 binary exists.
if not exist "node_modules\@esbuild\win32-x64\esbuild.exe" (
  echo [admin] installing esbuild platform binary...
  call npm install --no-save --cache "%NPM_CACHE%" --no-audit --no-fund @esbuild/win32-x64@0.25.12
)

echo [admin] current dir: %CD%
echo [admin] starting frontend at http://127.0.0.1:5174
call npm run dev
