@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0.."

if exist "bridge\bridge.pid" (
  set /p PID=<"bridge\bridge.pid"
  if defined PID (
    taskkill /PID !PID! /F >nul 2>&1
    del "bridge\bridge.pid" >nul 2>&1
    echo [bridge] stopped PID=!PID!
    exit /b 0
  )
)

for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":8765" ^| findstr "LISTENING"') do set "PID=%%p"
if defined PID (
  taskkill /PID !PID! /F >nul 2>&1
  del "bridge\bridge.pid" >nul 2>&1
  echo [bridge] stopped PID=!PID! ^(port 8765^)
  exit /b 0
)

echo [bridge] not running
exit /b 0