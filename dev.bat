@echo off
REM Developer-client leads. Double-click = fetch + score + Excel, then opens the folder.
REM With arguments, passes them through, e.g.:  dev.bat run --service automation ai
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Not set up yet. Double-click setup.bat first.
    pause
    exit /b 1
)
if "%~1"=="" (
    ".venv\Scripts\python.exe" -m leadgen dev run
    start "" "exports\dev"
    pause
    exit /b
)
".venv\Scripts\python.exe" -m leadgen dev %*
endlocal
