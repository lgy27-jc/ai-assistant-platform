@echo off
REM Windows 双击/命令行入口：绕过 PowerShell 执行策略限制（无需管理员）
setlocal
chcp 65001 >nul
set PYTHONUTF8=1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0check.ps1" %*