@echo off
REM Double-click to start ToolNest on Windows (after the first-time setup in README.md)
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  python -m venv .venv
  .venv\Scripts\pip install -r requirements.txt
)
start "" http://127.0.0.1:5000
.venv\Scripts\python app.py
pause
