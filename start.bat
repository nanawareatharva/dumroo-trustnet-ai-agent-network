@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found at .venv\
    echo Run these first:
    echo   python -m venv .venv
    echo   .venv\Scripts\pip.exe install -r requirements.txt
    pause
    exit /b 1
)

if not exist "console-ui\node_modules" (
    echo [ERROR] Frontend dependencies not found at console-ui\node_modules\
    echo Run this first:
    echo   cd console-ui ^&^& npm install
    pause
    exit /b 1
)

echo [1/2] Starting Dumroo AI Agent Network (Registry + 4 Agents) on http://127.0.0.1:8000 ...
start "Dumroo Agent Network (Port 8000)" /D "%~dp0" cmd /k ".venv\Scripts\python.exe run_demo.py --serve"

echo Waiting for Registry on port 8000...
powershell -NoProfile -Command "for ($i=0; $i -lt 20; $i++) { try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 1; if ($r.StatusCode -eq 200) { Write-Host 'Registry is UP!'; exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }; Write-Host 'Registry did not answer yet - check its window for errors.'; exit 1"

echo [2/2] Starting Next.js Console UI on http://localhost:3000 ...
start "Dumroo Console UI (Port 3000)" /D "%~dp0console-ui" cmd /k "npm.cmd run dev"

echo.
echo Both services launched! Keep BOTH terminal windows open, then visit:
echo   http://localhost:3000
echo.
