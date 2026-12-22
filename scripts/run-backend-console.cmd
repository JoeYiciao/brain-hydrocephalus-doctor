@echo off
setlocal
title BRAINING Backend - http://127.0.0.1:8000
set "PROJECT_ROOT=%~dp0.."

if exist "%PROJECT_ROOT%\.venv\Scripts\python.exe" (
    set "PROJECT_PYTHON=%PROJECT_ROOT%\.venv\Scripts\python.exe"
) else if exist "%PROJECT_ROOT%\venv\Scripts\python.exe" (
    set "PROJECT_PYTHON=%PROJECT_ROOT%\venv\Scripts\python.exe"
) else (
    echo [BRAINING Backend] Project Python is missing. Run BRAINING_Setup.exe first.
    pause
    exit /b 1
)

cd /d "%PROJECT_ROOT%\Brain Hemorrhage Interface\backend"
echo [BRAINING Backend] Starting on http://127.0.0.1:8000
echo [BRAINING Backend] Close this window to stop the backend.
echo.
"%PROJECT_PYTHON%" main.py
set "SERVICE_EXIT=%ERRORLEVEL%"
echo.
echo [BRAINING Backend] Stopped with exit code %SERVICE_EXIT%.
echo Press any key to close this window.
pause >nul
exit /b %SERVICE_EXIT%
