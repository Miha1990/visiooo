@echo off
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0ops\commit.ps1"
exit /b %errorlevel%
