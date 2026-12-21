@echo off
setlocal enabledelayedexpansion
echo ======================================================
echo   Smart Krishi Access - Windows 11 Setup Script
echo ======================================================

set "PY_CMD="
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
) else (
    where python >nul 2>&1
    if !errorlevel! equ 0 (
        set "PY_CMD=python"
    )
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3.12+ not found. Please install Python 3.12 from python.org.
    pause
    exit /b 1
)

echo Using Python: "%PY_CMD%"
"%PY_CMD%" --version

if not exist ".venv" (
    echo Creating virtual environment (.venv)...
    "%PY_CMD%" -m venv .venv --system-site-packages
)

echo Checking/installing dependencies via python -m pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [WARN] pip install encountered a warning or offline environment; verifying core imports...
)

".venv\Scripts\python.exe" -c "import fastapi, uvicorn, jinja2, bcrypt, pydantic, sqlite3; print('[OK] Core packages verified.')"
if %errorlevel% neq 0 (
    echo [ERROR] Missing required core Python packages. Connect to internet and run setup.bat again.
    pause
    exit /b 1
)

echo Initializing SQLite database and sample data...
".venv\Scripts\python.exe" -c "from database.seed_data import seed_database; seed_database(); print('[OK] Database initialized.')"

echo.
echo ======================================================
echo   Setup Complete! Run run.bat to start the server.
echo ======================================================
pause
