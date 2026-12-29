@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=py -3
where py >nul 2>nul || set PY=python
%PY% -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>nul
if errorlevel 1 (
  echo Python 3.11 or newer is required: https://www.python.org/downloads/
  echo During setup, tick "Add python.exe to PATH".
  pause
  exit /b 1
)
if not exist ".venv\installed.txt" (
  echo Installing requirements, first run only...
  %PY% -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
  if errorlevel 1 (
    echo Installation failed. Check your internet connection and try again.
    pause
    exit /b 1
  )
  echo ok> ".venv\installed.txt"
)
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Put your API keys in the file that just opened and save it.
  start "" notepad ".env"
  echo When you have saved it, come back here.
  pause
)
".venv\Scripts\python.exe" run.py
pause
