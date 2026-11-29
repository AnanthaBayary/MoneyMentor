@echo off
REM Double-click to start everything (activates the virtual environment if present).
cd /d %~dp0
if exist venv\Scripts\activate.bat call venv\Scripts\activate.bat
python start.py
pause
