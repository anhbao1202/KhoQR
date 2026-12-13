@echo off
chcp 65001 > nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Chay setup_windows.bat truoc & pause & exit /b 1)
echo Backend: http://127.0.0.1:8000/docs
echo Mobile Web: http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
pause
