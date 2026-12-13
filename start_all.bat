S@echo off
chcp 65001 > nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Chay setup_windows.bat truoc & pause & exit /b 1)
start "KhoQR FastAPI" cmd /k ""%~dp0start_server.bat""
timeout /t 3 /nobreak >nul
call start_desktop.bat
