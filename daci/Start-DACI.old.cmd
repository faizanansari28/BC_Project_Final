@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul || (echo Install Python 3.12 with the Windows py launcher first. & pause & exit /b 1)
where npm.cmd >nul 2>nul || (echo Install Node.js 24 LTS first. & pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" (py -3.12 -m venv .venv || goto :failed)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto :failed
if not exist "node_modules\.bin\hardhat.cmd" (call npm.cmd ci || goto :failed)
".venv\Scripts\python.exe" scripts\start_demo.py
if errorlevel 1 goto :failed
exit /b 0
:failed
echo Startup stopped. Read the message above and the troubleshooting section in README.md.
pause
exit /b 1
