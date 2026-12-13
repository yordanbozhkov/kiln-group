@echo off
rem Writes a diagnostics zip (recent logs, tool versions, setup record) for a Kiln problem report.
rem It reads files on this computer only and sends nothing anywhere. Pass -DataDir if Kiln was started with one.
rem This file must keep Windows (CRLF) line endings.
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\diagnostics.ps1 %*
pause
