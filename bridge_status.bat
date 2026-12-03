@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "NOPAUSE="
if /i "%~1"=="--no-pause" set "NOPAUSE=1"

".venv\Scripts\python.exe" "scripts\bridge_info.py"
if not defined NOPAUSE pause
endlocal