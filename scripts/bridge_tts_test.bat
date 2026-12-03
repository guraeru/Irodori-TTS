@echo off
cd /d "%~dp0.."
".venv\Scripts\python.exe" scripts\bridge_tts_test.py > outputs\bridge_test\last_test.txt 2>&1
type outputs\bridge_test\last_test.txt