@echo off
REM Run the voice audition generator in the background log.
REM Usage: scripts\run_preview.bat [extra args for generate_voice_preview.py]
setlocal
cd /d "%~dp0.."

if not exist logs mkdir logs
for /f "tokens=1-3 delims=/- " %%a in ("%DATE%") do set "TODAY=%%a-%%b-%%c"
set "LOG=logs\preview_%TODAY%.log"

if not exist ".venv\Scripts\python.exe" (
  echo [preview] .venv not found. Run scripts\setup_env.bat first.
  exit /b 1
)

echo [preview] started %DATE% %TIME% > "%LOG%"
".venv\Scripts\python.exe" scripts\generate_voice_preview.py --save-lines %* >> "%LOG%" 2>&1
set "CODE=%ERRORLEVEL%"
echo [preview] exit code: %CODE% >> "%LOG%"
echo [preview] finished %DATE% %TIME% >> "%LOG%"
if not "%CODE%"=="0" exit /b %CODE%
exit /b 0