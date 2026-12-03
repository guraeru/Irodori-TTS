@echo off
setlocal
cd /d "%~dp0.."

if not exist logs mkdir logs
for /f "tokens=1-3 delims=/- " %%a in ("%DATE%") do set "TODAY=%%a-%%b-%%c"
set "LOG=logs\tailscale_install_%TODAY%.log"

echo [tailscale-install] started %DATE% %TIME% > "%LOG%"
choco install tailscale -y --no-progress >> "%LOG%" 2>&1
echo [tailscale-install] exit code: %ERRORLEVEL% >> "%LOG%"
echo [tailscale-install] finished %DATE% %TIME% >> "%LOG%"