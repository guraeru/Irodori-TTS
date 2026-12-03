@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Irodori-TTS Bridge

set "NOPAUSE="
if /i "%~1"=="--no-pause" set "NOPAUSE=1"

echo ============================================
echo  Irodori-TTS Bridge
echo ============================================

if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] .venv が見つかりません。scripts\setup_env.bat を実行してください。
  goto :end
)
if not exist "bridge\.env" (
  echo [ERROR] bridge\.env が見つかりません。scripts\init_bridge_env.py を実行してください。
  goto :end
)

set "TS=%ProgramFiles%\Tailscale\tailscale.exe"
if not exist "%TS%" set "TS=tailscale"
"%TS%" ip -4 > "%TEMP%\irodori_tsip.txt" 2>nul
set /p TSIP=<"%TEMP%\irodori_tsip.txt"
if "%TSIP%"=="" (
  echo [ERROR] Tailscale が未ログインです。次を実行してログインしてください:
  echo    "%TS%" up
  goto :end
)

call "scripts\start_bridge.bat"
if errorlevel 1 (
  echo [ERROR] 起動に失敗しました。logs\bridge_*.log を確認してください。
  goto :end
)

echo.
echo モデルの準備を待っています...
".venv\Scripts\python.exe" "scripts\wait_bridge_ready.py"
if errorlevel 1 (
  echo [ERROR] 起動確認に失敗しました。logs\bridge_*.log を確認してください。
  goto :end
)

echo.
echo 起動しました。
echo   Health : http://%TSIP%:8765/health
echo   TTS    : http://%TSIP%:8765/tts
echo   停止   : stop_bridge.bat をダブルクリック
echo   状態   : bridge_status.bat をダブルクリック

:end
if not defined NOPAUSE pause
endlocal