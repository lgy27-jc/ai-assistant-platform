@echo off
setlocal
cd /d "%~dp0frontend"

rem 某些机器上全局 npm cache 指向不可写目录（如 D:\Dev\nodejs\npm_cache，EPERM），
rem 统一改到当前用户目录，保证首次安装能成功。
set "NPM_CACHE=%USERPROFILE%\.npm-cache"
if not exist "%NPM_CACHE%" mkdir "%NPM_CACHE%"

if not exist "node_modules\.bin\vite" (
  echo [admin] installing frontend dependencies...
  call npm install --cache "%NPM_CACHE%" --no-audit --no-fund
  if errorlevel 1 (
    echo [admin] npm install failed, please check the error above.
    exit /b 1
  )
)

rem npm 11 的默认 allowScripts 策略可能跳过 esbuild 的 postinstall，
rem 导致缺少平台二进制（vite 报 "esbuild binary not found"）。这里兜底补装。
if not exist "node_modules\@esbuild\win32-x64\esbuild.exe" (
  echo [admin] installing esbuild platform binary...
  call npm install --no-save --cache "%NPM_CACHE%" --no-audit --no-fund @esbuild/win32-x64@0.25.12
)

echo [admin] starting frontend at http://127.0.0.1:5174
call npm run dev
