@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title DACI - BC Project Launcher

if not exist "manage.py" goto :missing_project
if not exist ".venv\Scripts\python.exe" goto :missing_python
if not exist "package.json" goto :missing_project

echo ==========================================
echo  DACI - Blockchain Credential Verification
echo ==========================================
echo.

echo [1/3] Checking the local blockchain...
call :rpc_ready
if errorlevel 1 (
    echo Starting blockchain in a separate window...
    start "BC Blockchain - Keep Open" /D "%CD%" cmd /k "npm.cmd run chain"
    call :wait_rpc
    if errorlevel 1 goto :rpc_failed
) else (
    echo Blockchain already running. Reusing it.
)

echo.
echo [2/3] Checking your saved demo deployment...
".venv\Scripts\python.exe" manage.py init --demo
if errorlevel 1 (
    echo.
    echo Initialization did not complete.
    echo If the message above says "saved deployment is not on this node",
    echo your Hardhat blockchain was restarted and its old test state is gone.
    echo.
    echo WARNING: A fresh demo may replace local demo records.
    echo Choose N if you need to preserve previous local records.
    choice /C YN /N /M "Create a fresh local demo now? [Y/N]: "
    if errorlevel 2 goto :init_cancelled
    ".venv\Scripts\python.exe" manage.py init --fresh --demo
    if errorlevel 1 goto :init_failed
)

echo.
echo [3/3] Checking website on http://127.0.0.1:5000 ...
call :website_ready
if errorlevel 1 (
    echo Starting website in a separate window...
    start "BC Website - Keep Open" /D "%CD%" cmd /k ".venv\Scripts\python.exe manage.py serve"
    call :wait_website
    if errorlevel 1 goto :website_failed
) else (
    echo Website already running. Reusing it.
)

echo.
echo BC Project is ready. Opening your browser...
start "" "http://127.0.0.1:5000/"
echo Leave the BC Blockchain and BC Website windows open while using it.
exit /b 0

:rpc_ready
powershell -NoProfile -ExecutionPolicy Bypass -Command "$b=@{jsonrpc='2.0';method='eth_chainId';params=@();id=1}|ConvertTo-Json -Compress;try{$r=Invoke-RestMethod -Uri 'http://127.0.0.1:8545' -Method Post -Body $b -ContentType 'application/json' -TimeoutSec 2; if($r.result -eq '0x7a69'){exit 0}else{exit 1}}catch{exit 1}"
exit /b %errorlevel%

:website_ready
powershell -NoProfile -ExecutionPolicy Bypass -Command "try{$r=Invoke-WebRequest -Uri 'http://127.0.0.1:5000/' -UseBasicParsing -TimeoutSec 2; if($r.StatusCode -ge 200 -and $r.StatusCode -lt 400){exit 0}else{exit 1}}catch{exit 1}"
exit /b %errorlevel%

:wait_rpc
powershell -NoProfile -ExecutionPolicy Bypass -Command "$b=@{jsonrpc='2.0';method='eth_chainId';params=@();id=1}|ConvertTo-Json -Compress;for($i=0;$i -lt 40;$i++){try{$r=Invoke-RestMethod -Uri 'http://127.0.0.1:8545' -Method Post -Body $b -ContentType 'application/json' -TimeoutSec 2;if($r.result -eq '0x7a69'){exit 0}}catch{};Start-Sleep -Seconds 1};exit 1"
exit /b %errorlevel%

:wait_website
powershell -NoProfile -ExecutionPolicy Bypass -Command "for($i=0;$i -lt 40;$i++){try{$r=Invoke-WebRequest -Uri 'http://127.0.0.1:5000/' -UseBasicParsing -TimeoutSec 2;if($r.StatusCode -ge 200 -and $r.StatusCode -lt 400){exit 0}}catch{};Start-Sleep -Seconds 1};exit 1"
exit /b %errorlevel%

:missing_project
echo ERROR: Place this file inside BC_Project\daci, beside manage.py and package.json.
pause
exit /b 1
:missing_python
echo ERROR: Cannot find .venv\Scripts\python.exe. The local Python environment is missing.
pause
exit /b 1
:rpc_failed
echo ERROR: Hardhat blockchain did not respond on port 8545.
echo Look at the BC Blockchain terminal for the exact error.
echo If the port is occupied by another app, close that app first.
pause
exit /b 1
:init_cancelled
echo No reset was performed by this launcher. Closing safely.
pause
exit /b 1
:init_failed
echo ERROR: Fresh demo initialization failed. Read the error above.
pause
exit /b 1
:website_failed
echo ERROR: The BC website did not respond on port 5000.
echo Look at the BC Website terminal for the exact error.
pause
exit /b 1
