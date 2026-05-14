@echo off
:: FIM Monitor — One-time Windows setup
:: Run as Administrator
setlocal

set PROJ=%~dp0
cd /d "%PROJ%"

echo =============================================
echo   FIM Monitor — Windows Setup
echo =============================================
echo.

:: ── Python check ──────────────────────────────────────────────────────────────
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found.
    echo         Download Python 3.11+ from https://www.python.org/downloads/
    echo         Make sure to check "Add Python to PATH" during install.
    pause & exit /b 1
)
echo [FIM] Python OK

:: ── Redis check ───────────────────────────────────────────────────────────────
redis-cli ping >nul 2>&1
if errorlevel 1 (
    echo.
    echo [FIM] Redis not found. Install one of these before continuing:
    echo.
    echo   Option 1 - Memurai ^(easiest, installs as a Windows service^):
    echo     Download: https://www.memurai.com/
    echo.
    echo   Option 2 - WSL2:
    echo     Run in PowerShell as Admin:
    echo       wsl --install
    echo     Then in WSL terminal:
    echo       sudo apt-get install -y redis-server
    echo       sudo service redis-server start
    echo.
    pause & exit /b 1
)
echo [FIM] Redis OK

:: ── Virtual environment ────────────────────────────────────────────────────────
if not exist "venv" (
    echo [FIM] Creating virtual environment...
    python -m venv venv
)
echo [FIM] Virtual environment ready.

:: ── Dependencies ──────────────────────────────────────────────────────────────
echo [FIM] Installing dependencies...
venv\Scripts\pip install -r requirements.txt --quiet
if errorlevel 1 ( echo [ERROR] pip install failed & pause & exit /b 1 )

:: pywin32 post-install hook (needed for Windows service support)
venv\Scripts\python venv\Scripts\pywin32_postinstall.py -install >nul 2>&1

echo [FIM] Dependencies installed.

:: ── Logs directory ────────────────────────────────────────────────────────────
if not exist "logs" mkdir logs

:: ── .env ──────────────────────────────────────────────────────────────────────
if not exist ".env" (
    echo [FIM] Creating .env from template...
    (
        echo SECRET_KEY=dev-secret-key-change-in-production
        echo DEBUG=True
        echo ALLOWED_HOSTS=localhost,127.0.0.1
        echo REDIS_URL=redis://127.0.0.1:6379
        echo EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
        echo DEFAULT_FROM_EMAIL=fim-monitor@localhost
        echo ALERT_RECIPIENTS=
        echo FIM_WATCHED_PATHS=C:\Users\%USERNAME%\Documents
        echo FIM_SCAN_INTERVAL_SECONDS=300
    ) > .env
    echo [FIM] .env created. Edit FIM_WATCHED_PATHS to the folder you want to monitor.
) else (
    echo [FIM] .env already exists, skipping.
)

:: ── Migrations ────────────────────────────────────────────────────────────────
echo [FIM] Running database migrations...
set DJANGO_SETTINGS_MODULE=fim_monitor.settings
venv\Scripts\python manage.py migrate --run-syncdb --verbosity 0
if errorlevel 1 ( echo [ERROR] Migrations failed & pause & exit /b 1 )

echo.
echo =============================================
echo   Setup complete!
echo   Run start_windows.bat (as Administrator) to start.
echo =============================================
echo.
pause
endlocal
