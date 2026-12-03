@echo off
REM Generate the N4 emotion verification set in the background log.
setlocal
cd /d "%~dp0.."

if not exist logs mkdir logs
for /f "tokens=1-3 delims=/- " %%a in ("%DATE%") do set "TODAY=%%a-%%b-%%c"
set "LOG=logs\emotion_%TODAY%.log"

if not exist ".venv\Scripts\python.exe" (
  echo [emotion] .venv not found. Run scripts\setup_env.bat first.
  exit /b 1
)

echo [emotion] started %DATE% %TIME% > "%LOG%"
".venv\Scripts\python.exe" scripts\generate_emotion_set.py %* >> "%LOG%" 2>&1
set "CODE=%ERRORLEVEL%"
echo [emotion] exit code: %CODE% >> "%LOG%"
echo [emotion] finished %DATE% %TIME% >> "%LOG%"
if not "%CODE%"=="0" exit /b %CODE%
exit /b 0