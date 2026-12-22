@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_braining.ps1"
set "STOP_EXIT=%ERRORLEVEL%"
echo.
pause
exit /b %STOP_EXIT%
