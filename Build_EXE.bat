@echo off
cd /d "%~dp0"
py -3 -m pip install pyinstaller
if errorlevel 1 goto end
py -3 -m PyInstaller --noconfirm WorkloadPlanner.spec
:end
pause
