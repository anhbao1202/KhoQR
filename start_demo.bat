@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Chay setup_windows.bat truoc & pause & exit /b 1)
".venv\Scripts\python.exe" seed_demo.py
if errorlevel 1 (pause & exit /b 1)
set "KHOQR_DB_PATH=data\demo.db"
set "KHOQR_API_URL=http://127.0.0.1:8011"
echo KhoQR Smart DEMO %KHOQR_API_URL%
start "KhoQR Demo API" ".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8011
".venv\Scripts\python.exe" -m desktop.main
endlocal
