@echo off
setlocal
cd /d "%~dp0"

:: Request Administrator privileges so Windows Firewall, QoS, and Wi-Fi scan controls work
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Requesting Administrator privileges for Wi-Fi Boost Guard...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

:: Stop any older Wi-Fi Boost Guard instance holding port 8765 so updates always take effect
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }; Start-Sleep -Milliseconds 400"

set "PYTHONW=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%PYTHONW%" set "PYTHONW=%~dp0.venv\Scripts\python.exe"

start "" "%PYTHONW%" -m wifi_boost.app --open-dashboard
endlocal
