@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0.."

if not exist ".venv\Scripts\pythonw.exe" (
  echo [bridge] .venv not found. Run scripts\setup_env.bat first.
  exit /b 1
)
if not exist "bridge\.env" (
  echo [bridge] bridge\.env not found. Run scripts\init_bridge_env.py first.
  exit /b 1
)

set "TS=%ProgramFiles%\Tailscale\tailscale.exe"
if not exist "%TS%" set "TS=tailscale"
"%TS%" ip -4 > "%TEMP%\irodori_tsip.txt" 2>nul
set /p TSIP=<"%TEMP%\irodori_tsip.txt"
if "%TSIP%"=="" (
  echo [bridge] Tailscale is not ready. Log in with: tailscale up
  exit /b 1
)

if exist "bridge\bridge.pid" (
  set /p PID=<"bridge\bridge.pid"
  tasklist /FI "PID eq !PID!" 2>nul | findstr /C:"!PID!" >nul && (
    echo [bridge] already running PID=!PID!
    exit /b 0
  )
  del "bridge\bridge.pid" >nul 2>&1
)

netstat -ano | findstr ":8765" | findstr "LISTENING" >nul
if not errorlevel 1 (
  echo [bridge] already listening on port 8765
  exit /b 0
)

start "" /min ".venv\Scripts\pythonw.exe" "bridge\run.py"
set /a TRIES=0
:wait_start
timeout /t 1 /nobreak >nul
if exist "bridge\bridge.pid" goto bridge_ready
set /a TRIES+=1
if %TRIES% lss 20 goto wait_start
echo [bridge] failed to start. See logs\bridge_*.log
exit /b 1

:bridge_ready
set /p PID=<"bridge\bridge.pid"
echo [bridge] started PID=!PID! on %TSIP%
exit /b 0