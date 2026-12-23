@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python virtual environment...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo Python 3.11 or newer is required. Install it from https://www.python.org/downloads/
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r backend\requirements.txt
if errorlevel 1 ( echo Dependency installation failed. Check your internet connection. & pause & exit /b 1 )
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo A .env file was created. Paste your Anthropic API key into it, save, and close Notepad.
  notepad .env
)
".venv\Scripts\python.exe" run.py
pause
