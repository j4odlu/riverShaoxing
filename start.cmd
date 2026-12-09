@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
set "startup_exit=%errorlevel%"
if not "%startup_exit%"=="0" (
  echo.
  echo Startup failed. See the message above and .local\startup logs.
)
pause
exit /b %startup_exit%
