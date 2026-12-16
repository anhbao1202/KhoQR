@echo off
chcp 65001 > nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Chay setup_windows.bat truoc & pause & exit /b 1)
".venv\Scripts\python.exe" -c "import urllib.request,json,sys;sys.exit(0 if json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=2)).get('message')=='KhoQR server running' else 1)" 2>nul
if not errorlevel 1 goto desktop
start "KhoQR FastAPI" cmd /k ""%~dp0start_server.bat""
timeout /t 3 /nobreak >nul
:desktop
call start_desktop.bat
