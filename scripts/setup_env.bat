@echo off
REM Setup script for Irodori-TTS on Windows / RTX 3090 (CUDA 12.8 wheels)
REM Usage: scripts\setup_env.bat
setlocal
cd /d "%~dp0.."

if not exist logs mkdir logs
for /f "tokens=1-3 delims=/- " %%a in ("%DATE%") do set "TODAY=%%a-%%b-%%c"
set "LOG=logs\setup_%TODAY%.log"

echo [setup] started %DATE% %TIME% > "%LOG%"
"%USERPROFILE%\.local\bin\uv.exe" sync --extra cu128 >> "%LOG%" 2>&1
echo [setup] uv sync exit code: %ERRORLEVEL% >> "%LOG%"

if not exist ".venv\Scripts\python.exe" (
  echo [setup] .venv was not created. See %LOG%
  exit /b 1
)

".venv\Scripts\python.exe" -c "import torch; print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else '')" >> "%LOG%" 2>&1
echo [setup] finished %DATE% %TIME% >> "%LOG%"
echo [setup] log: %LOG%