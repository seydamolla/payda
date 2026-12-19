@echo off
cd /d "%~dp0"
echo PAYDA Quality Lab - http://127.0.0.1:8765
".venv\Scripts\python.exe" -m lab.server
if errorlevel 1 pause
