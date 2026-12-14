@echo off
cd /d "%~dp0"
py -3 planner.py
if errorlevel 1 pause
