@echo off
rem Kiln: one-click start for this computer. Installs the pinned toolchain on first use, then starts Kiln.
cd /d "%~dp0"
if not exist ".tools\godot" (
  echo First start: installing the pinned toolchain into .tools. It downloads Node.js, Python, Godot and the project dependencies, which takes several minutes.
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1 || goto :failed
)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\dev.ps1 %* || goto :failed
echo.
echo Kiln is running. Close it with "Stop Kiln.cmd".
exit /b 0
:failed
echo.
echo Kiln did not start. The message above says why.
pause
exit /b 1
