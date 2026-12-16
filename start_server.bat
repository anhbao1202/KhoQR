@echo off
chcp 65001 > nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Chay setup_windows.bat truoc & pause & exit /b 1)
echo Backend: http://127.0.0.1:8000/docs
echo KhoQR Mobile: https://laptop-1g7gj9fo.taila6a269.ts.net/
".venv\Scripts\python.exe" -c "import urllib.request,json,sys;sys.exit(0 if json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=2)).get('message')=='KhoQR server running' else 1)" 2>nul
if not errorlevel 1 (
    echo KhoQR dang chay. Mo duong dan tren dien thoai.
    pause
    exit /b 0
)
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
pause
