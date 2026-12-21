@echo off
setlocal
echo ======================================================
echo   Starting Smart Krishi Access on http://127.0.0.1:8000
echo ======================================================

if exist ".venv\Scripts\python.exe" (
    set "PY_EXEC=.venv\Scripts\python.exe"
) else if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PY_EXEC=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
) else (
    set "PY_EXEC=python"
)

echo Initializing database if needed...
"%PY_EXEC%" -c "from database.seed_data import seed_database; seed_database()"

echo Opening server at http://127.0.0.1:8000 (Press CTRL+C to stop)...
start "" http://127.0.0.1:8000
"%PY_EXEC%" -m uvicorn app:app --host 127.0.0.1 --port 8000
