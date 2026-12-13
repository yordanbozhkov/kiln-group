@echo off
rem Stops the Kiln processes that "Start Kiln.cmd" started, and nothing else.
rem Pass the same -DataDir you gave "Start Kiln.cmd", for example: "Stop Kiln.cmd" -DataDir "D:\Kiln data"
rem This file must keep Windows (CRLF) line endings.
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1 %*
pause
