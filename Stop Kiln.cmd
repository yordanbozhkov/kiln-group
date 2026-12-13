@echo off
rem Stops the Kiln processes that "Start Kiln.cmd" started, and nothing else.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1
pause
