@echo off
REM Finance leads (IB / VC / PE). Double-click = full weekly refresh, then opens the Excel folder.
REM With arguments, passes them through, e.g.:  finance.bat refresh --region middle_east --type vc
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Not set up yet. Double-click setup.bat first.
    pause
    exit /b 1
)
if "%~1"=="" (
    echo Running the full finance refresh. It takes about 15-40 minutes; you can keep working.
    ".venv\Scripts\python.exe" -m leadgen finance refresh
    start "" "exports\finance"
    pause
    exit /b
)
".venv\Scripts\python.exe" -m leadgen finance %*
endlocal
