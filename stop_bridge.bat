@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "NOPAUSE="
if /i "%~1"=="--no-pause" set "NOPAUSE=1"

call "scripts\stop_bridge.bat"
if not defined NOPAUSE pause
endlocal