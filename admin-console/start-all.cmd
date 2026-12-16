@echo off
setlocal
start "ai-admin-backend" cmd /k "%~dp0start-backend.cmd"
start "ai-admin-frontend" cmd /k "%~dp0start-frontend.cmd"
echo Backend:  http://127.0.0.1:8100/docs
echo Frontend: http://127.0.0.1:5174
