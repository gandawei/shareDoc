@echo off
chcp 65001 >nul
cd /d "%~dp0.."

echo ============================================
echo   ShareDoc Server - Startup
echo ============================================
echo.

REM Check .env file
if not exist "server\.env" (
    echo [ERROR] server\.env not found. Please copy server\.env.example to server\.env and configure it.
    pause
    exit /b 1
)

REM Create required directories
if not exist "uploads" mkdir uploads

REM Auto-create virtual environment
set PYTHON=python
if not exist "venv\Scripts\python.exe" (
    echo [INFO] Creating virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment. Please confirm Python is installed and in PATH.
        pause
        exit /b 1
    )
    echo [INFO] Virtual environment created.
)
set PYTHON=venv\Scripts\python.exe

REM Install dependencies
echo [INFO] Installing dependencies...
%PYTHON% -m pip install -r server\requirements.txt -q

REM Start server
echo [INFO] Starting server at http://0.0.0.0:8002
%PYTHON% -m uvicorn server.main:app --host 0.0.0.0 --port 8002 --log-level info

pause
