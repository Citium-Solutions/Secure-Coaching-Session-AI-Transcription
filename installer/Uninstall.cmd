@echo off
setlocal EnableExtensions
title Uninstall Secure Coaching Session AI Transcription
set "DEST=%~dp0"
if "%DEST:~-1%"=="\" set "DEST=%DEST:~0,-1%"
"%DEST%\runtime\python.exe" "%DEST%\app\uninstall.py" --dest "%DEST%"
if errorlevel 2 exit /b 0
if errorlevel 1 (
  pause
  exit /b 1
)
cd /d "%TEMP%"
start "" /min cmd /c "timeout /t 3 /nobreak >nul & rmdir /s /q "%DEST%""
exit /b 0
