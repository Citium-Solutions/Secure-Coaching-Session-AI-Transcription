@echo off
setlocal EnableExtensions
title Secure Coaching Session AI Transcription setup
cd /d "%~dp0"

if not exist "%~dp0installer\install.py" goto notextracted
if /i "%PROCESSOR_ARCHITECTURE%"=="x86" if not defined PROCESSOR_ARCHITEW6432 goto not64

set "DEST=%LOCALAPPDATA%\Programs\SecureCoachingTranscription"
set "PYVER=3.12.10"
set "PYZIP=python-%PYVER%-embed-amd64.zip"
set "PYURL=https://www.python.org/ftp/python/%PYVER%/%PYZIP%"

echo.
echo   Secure Coaching Session AI Transcription 1.0.8-alpha.3: setup
echo   ==============================================================
echo.
echo   This installs an app that turns recordings of coaching sessions into
echo   transcripts on this computer. Once it is installed, the app works
echo   offline: recordings and transcripts never leave this computer.
echo.
echo   What setup will do. It asks you before every download.
echo.
echo     1. Download the Python runtime the app runs on
echo          11 MB from python.org, checked for its official signature
echo     2. Check this computer: processor, memory and disk space
echo     3. Download the app's software libraries
echo          about 185 MB from pypi.org, each file checked against a fingerprint
echo     4. Download the main speech models, then time them on this computer
echo          1.7 GB from huggingface.co and github.com, each file checked
echo     5. Offer optional models, with a recommendation for this computer
echo          up to 4.8 GB more: higher accuracy, English translation, a light model
echo     6. Test everything offline, add shortcuts, offer a firewall rule
echo.
echo   To download:  about 1.9 GB, or 6.7 GB with every optional model.
echo                 At 50 Mbit/s that takes about 5 to 20 minutes.
echo   Disk space:   about 2.2 GB, or 7.1 GB with every optional model.
echo   Installs to:  %DEST%
echo   No administrator rights are needed, except for the optional firewall rule.
echo.
echo   Setup only downloads. The download sites see an ordinary download request,
echo   as with any website. Nothing about you or your sessions is sent anywhere.
echo.
choice /C YN /N /M "  Start setup? Press Y for yes or N for no: "
if errorlevel 2 goto cancelled

echo.
echo   ------------------------------------------------------------------------
echo   Step 1 of 6: The Python runtime
echo   ------------------------------------------------------------------------
if exist "%DEST%\runtime\python.exe" goto runtimeok
echo   Downloading 11 MB from python.org...
if not exist "%DEST%\runtime" mkdir "%DEST%\runtime"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue';" ^
  "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;" ^
  "$zip=Join-Path $env:TEMP $env:PYZIP; Invoke-WebRequest -UseBasicParsing -Uri $env:PYURL -OutFile $zip;" ^
  "Expand-Archive -Path $zip -DestinationPath (Join-Path $env:DEST 'runtime') -Force; Remove-Item $zip;" ^
  "foreach ($f in 'python.exe','pythonw.exe','python312.dll') {" ^
  "  $s = Get-AuthenticodeSignature (Join-Path (Join-Path $env:DEST 'runtime') $f);" ^
  "  if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'Python Software Foundation') { throw ('Signature check failed for ' + $f) } }"
if errorlevel 1 goto runtimefail
> "%DEST%\runtime\python312._pth" (
  echo python312.zip
  echo .
  echo Lib\site-packages
  echo import site
)
echo   Done. It is signed by the Python Software Foundation: checked.
goto haveruntime

:runtimeok
echo   Already installed.

:haveruntime
"%DEST%\runtime\python.exe" "%~dp0installer\install.py" --source "%~dp0." --dest "%DEST%"
if errorlevel 2 goto stopped
if errorlevel 1 goto fail
echo.
pause
exit /b 0

:cancelled
echo.
echo   Setup cancelled. Nothing was downloaded or changed.
echo.
pause
exit /b 0

:stopped
echo.
pause
exit /b 0

:notextracted
echo.
echo   Please extract the zip file first:
echo   right-click it, choose "Extract All...", then open the new folder
echo   and double-click Install.cmd there.
goto fail

:not64
echo.
echo   This app needs 64-bit Windows 10 or 11.
goto fail

:runtimefail
echo.
echo   The Python runtime could not be downloaded or did not pass its signature check.
echo   Check your internet connection and try again. If your organisation blocks
echo   downloads from python.org, ask your IT team to allow it for this install.
rmdir /s /q "%DEST%\runtime" 2>nul
goto fail

:fail
echo.
echo   Setup did not finish. Nothing has been sent anywhere.
echo.
pause
exit /b 1
