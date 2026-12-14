@echo off
rem Double-click launcher: build isolated runtime -> start service -> wait warmup -> open page.
rem
rem Why a venv instead of the system Python: installing 400MB of deps into whatever
rem interpreter happens to be on PATH pollutes the user's machine and is unrepeatable.
rem The venv lives in %LOCALAPPDATA%\ai-assistant\venv and is created once.
rem
rem Force a base interpreter: set TA_PYTHON=D:\conda\envs\assistant\python.exe
rem
rem Kept ASCII-only on purpose: a .cmd with UTF-8 Chinese comments is read as GBK by
rem cmd.exe, and the mangled bytes break parsing.
setlocal
rem Console must speak UTF-8: start_local.py prints Chinese, and cmd.exe on an
rem English Windows (cp1252) turns that into UnicodeEncodeError before anything runs.
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
rem Install root follows AI_ASSISTANT_HOME (same rule as start_local.install_root),
rem so moving the ~1.7GB off a full C: drive is one variable, not two decisions.
if defined AI_ASSISTANT_HOME (set "ROOT=%AI_ASSISTANT_HOME%") else (set "ROOT=%LOCALAPPDATA%\ai-assistant")
set "VENV=%ROOT%\venv"
set "VPY=%VENV%\Scripts\python.exe"
set "HERE=%~dp0"
rem Version gate lives in one place: 3.10-3.13 only. A bare "import sys" is not enough,
rem because PATH often points at a freshly installed 3.14/3.15 where torch has no wheel.
set "VERCHK=import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)"

rem An existing runtime built by an unsupported interpreter is worse than none: every
rem launch would fail inside start_local.py, and the only way out is deleting a folder
rem the user does not know about. So verify it before trusting it, and rebuild if wrong.
if not exist "%VPY%" goto autoprobe
"%VPY%" -c "%VERCHK%" >nul 2>nul
if not errorlevel 1 goto run
echo Existing runtime uses an unsupported Python, rebuilding it ...
rmdir /s /q "%VENV%"

:autoprobe
if not defined TA_PYTHON goto detect
"%TA_PYTHON%" -c "%VERCHK%" >nul 2>nul
if errorlevel 1 goto badbase
echo Creating runtime with %TA_PYTHON% ...
"%TA_PYTHON%" -m venv "%VENV%"
if errorlevel 1 goto novenv
goto run

:detect

call :probe 3.12
call :probe 3.11
call :probe 3.10
call :probe 3.13
if not defined PYBASE py -3 -c "%VERCHK%" >nul 2>nul
if not errorlevel 1 if not defined PYBASE set "PYBASE=py -3"
if not defined PYBASE python -c "%VERCHK%" >nul 2>nul
if not errorlevel 1 if not defined PYBASE set "PYBASE=python"

if not defined PYBASE goto nopython

echo Creating isolated runtime in %VENV% (one time, ~10s) ...
%PYBASE% -m venv "%VENV%"
if errorlevel 1 goto novenv

:run
"%VPY%" "%HERE%start_local.py" %*
if errorlevel 1 pause
exit /b 0

:probe
py -%1 -c "%VERCHK%" >nul 2>nul
if not errorlevel 1 if not defined PYBASE set "PYBASE=py -%1"
exit /b 0

:nopython
echo.
echo No Python 3.10-3.13 found.
echo   Install Python 3.12 ^(tick "Add Python to PATH"^), then double-click again.
echo   Or point at an existing one, then double-click again:
echo     set TA_PYTHON=D:\path\to\python.exe
echo   Note: the py launcher only sees official installs, not conda/uv ones.
echo.
pause
exit /b 1

:badbase
echo.
echo TA_PYTHON is not a supported Python 3.10-3.13.
echo   Point it at a 3.10-3.13 interpreter, or run "set TA_PYTHON=" to auto-detect.
echo.
pause
exit /b 1

:novenv
echo.
echo Could not create the runtime. Try: set TA_PYTHON=^<full path to python.exe^>
echo.
pause
exit /b 1
