@echo off
REM Run the cute-voice exploration grid in the background log.
REM Usage: scripts\run_grid.bat [extra args for generate_voice_grid.py]
setlocal
cd /d "%~dp0.."

if not exist logs mkdir logs
for /f "tokens=1-3 delims=/- " %%a in ("%DATE%") do set "TODAY=%%a-%%b-%%c"
set "LOG=logs\grid_%TODAY%.log"

if not exist ".venv\Scripts\python.exe" (
  echo [grid] .venv not found. Run scripts\setup_env.bat first.
  exit /b 1
)

echo [grid] started %DATE% %TIME% > "%LOG%"
".venv\Scripts\python.exe" scripts\generate_voice_grid.py %* >> "%LOG%" 2>&1
set "CODE=%ERRORLEVEL%"
echo [grid] exit code: %CODE% >> "%LOG%"
echo [grid] finished %DATE% %TIME% >> "%LOG%"
if not "%CODE%"=="0" exit /b %CODE%
exit /b 0