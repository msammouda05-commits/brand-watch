@echo off
rem Double-click to start the app. The first time, it installs what it needs.
cd /d "%~dp0"
if exist ".venv\ready.txt" goto start
set "PY="
python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1 && set "PY=python"
if not defined PY py -3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1 && set "PY=py -3"
if not defined PY if exist "%USERPROFILE%\anaconda3\python.exe" set PY="%USERPROFILE%\anaconda3\python.exe"
if not defined PY (
    echo Python 3.10 or newer was not found. Install it from python.org, then try again.
    pause
    exit /b 1
)
echo Setting up, only needed the first time...
%PY% -m venv .venv
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Something went wrong while installing. Send a screenshot of this window.
    pause
    exit /b 1
)
echo ok> ".venv\ready.txt"
:start
".venv\Scripts\python.exe" app.py
pause
