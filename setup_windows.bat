@echo off
chcp 65001 > nul
cd /d "%~dp0"
echo ========= KhoQR - Cai dat =========
if not exist ".venv\Scripts\python.exe" (
    py -3.11 -m venv .venv
    if errorlevel 1 py -3 -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
    echo KHONG TAO DUOC MOI TRUONG PYTHON. Can cai Python 3.11 tro len.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements-desktop.txt
if errorlevel 1 (
    echo Loi cai thu vien. Kiem tra ket noi Internet.
    pause
    exit /b 1
)
echo.
echo CAI DAT XONG. Tiep theo chay: create_admin.bat
pause
