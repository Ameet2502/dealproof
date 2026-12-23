@echo off
rem Windows: double-click this file.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Install Python 3.11 or newer from python.org first, then run this again.
  pause
  exit /b 1
)
if not exist .venv py -3 -m venv .venv
.venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo Setup failed. Send the message above to get help.
  pause
  exit /b 1
)
if not exist .env copy .env.example .env >nul
echo Open http://localhost:8000 in your browser. Close this window to stop.
.venv\Scripts\python -m dealproof
pause
