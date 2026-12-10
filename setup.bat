@echo off
REM One-time setup for Windows. Double-click it, or run:  setup.bat --name "Your Name" --email you@example.org
setlocal
cd /d "%~dp0"
echo.
echo ===== Lead Scraper setup =====
echo.

set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if defined PY goto have_python
python -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto have_python

echo Python 3.10 or newer is not installed.
where winget >nul 2>nul
if errorlevel 1 goto manual_python
echo Installing Python 3.12 with winget (Windows will ask for permission)...
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
echo.
echo Python installed. CLOSE this window and run setup.bat again.
goto end

:manual_python
echo Download it from https://www.python.org/downloads/
echo IMPORTANT: tick "Add python.exe to PATH" in the installer. Then run setup.bat again.
goto end

:have_python
echo Using: %PY%
if not exist ".venv\Scripts\python.exe" (
    echo Creating private Python environment in .venv ...
    %PY% -m venv .venv
    if errorlevel 1 goto fail
)
echo Installing packages (1-2 minutes the first time)...
".venv\Scripts\python.exe" -m pip install --upgrade pip -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt -q
if errorlevel 1 goto fail

".venv\Scripts\python.exe" -m leadgen setup %*
echo.
".venv\Scripts\python.exe" -m leadgen check
echo.
echo Next: double-click finance.bat (finance leads) or dev.bat (developer-client leads).
goto end

:fail
echo.
echo Setup FAILED. Copy the messages above and send them to whoever helps you (or your AI assistant).

:end
if "%~1"=="" pause
endlocal
