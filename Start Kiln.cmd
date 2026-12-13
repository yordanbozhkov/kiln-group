@echo off
rem Kiln: one-click start for this computer. Installs the pinned toolchain on first use, then starts Kiln.
rem Setup runs whenever .tools\setup-complete.json is missing, which setup writes only after every step succeeded,
rem so a first setup that failed part-way (for example offline) is simply retried. Arguments such as
rem -DataDir "D:\Kiln data" -ApiPort 8781 -WebPort 3011 are passed to scripts\dev.ps1.
rem This file must keep Windows (CRLF) line endings.
setlocal
cd /d "%~dp0"
if not exist ".tools\setup-complete.json" (
  echo Setting up Kiln: installing the pinned toolchain into .tools. It downloads Node.js, Python, Godot and the
  echo project dependencies. A set-up checkout measured about 1.2 GB on disk, and the downloads take several minutes.
  echo If it stops, run this file again to continue.
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1
  if errorlevel 1 (
    echo.
    echo Setup did not finish. The message above says why. Run "Start Kiln.cmd" again to retry.
    echo If PowerShell refused to run the script because of an execution policy set by your organisation,
    echo ask your administrator. If the files came from a downloaded zip, right-click the zip, choose
    echo Properties, tick Unblock, and extract it again.
    pause
    exit /b 1
  )
)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\dev.ps1 %*
if errorlevel 1 (
  echo.
  echo Kiln did not start. The message above says why.
  echo To send a report, double-click "Kiln Diagnostics.cmd": it writes a zip on this computer and sends nothing.
  pause
  exit /b 1
)
echo.
echo Kiln is running. Close it with "Stop Kiln.cmd" and pass it the same -DataDir if you gave one.
exit /b 0
