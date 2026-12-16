@echo off
cd /d "%~dp0"
py -3 -m pip install pyinstaller==6.16.0 reportlab==4.4.4 pywebview==5.4 || exit /b 1
py -3 -m unittest || exit /b 1
py -3 -m PyInstaller --clean --noconfirm WorkloadPlanner.spec || exit /b 1
py -3 -m PyInstaller --clean --noconfirm Launcher.spec || exit /b 1
py -3 package_release.py
