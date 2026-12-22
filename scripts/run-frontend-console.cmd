@echo off
setlocal
title BRAINING Frontend - http://127.0.0.1:5174
set "PROJECT_ROOT=%~dp0.."

where npm.cmd >nul 2>&1
if errorlevel 1 (
    echo [BRAINING Frontend] npm is missing. Run BRAINING_Setup.exe first.
    pause
    exit /b 1
)

cd /d "%PROJECT_ROOT%\Brain Hemorrhage Interface\Brain_Hemorrhage_Interface"
echo [BRAINING Frontend] Starting on http://127.0.0.1:5174
echo [BRAINING Frontend] Close this window to stop the frontend.
echo.
call npm.cmd run dev -- --host 127.0.0.1 --port 5174 --strictPort
set "SERVICE_EXIT=%ERRORLEVEL%"
echo.
echo [BRAINING Frontend] Stopped with exit code %SERVICE_EXIT%.
echo Press any key to close this window.
pause >nul
exit /b %SERVICE_EXIT%
