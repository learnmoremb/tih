@echo off
:: FIM Monitor — Windows startup script
:: Run as Administrator for access to protected paths (System32, etc.)
setlocal EnableDelayedExpansion

set PROJ=%~dp0
cd /d "%PROJ%"

set VENV=%PROJ%venv\Scripts
set DJANGO_SETTINGS_MODULE=fim_monitor.settings

:: ── .env ─────────────────────────────────────────────────────────────────────
if not exist ".env" (
    echo [FIM] Creating default .env ...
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
    echo [FIM] Created .env — edit FIM_WATCHED_PATHS if needed.
)

:: Load .env — skip comment lines and blank lines
for /f "usebackq tokens=1,* delims==" %%A in (`findstr /v "^#" .env ^| findstr /v "^$"`) do (
    set "%%A=%%B"
)

:: ── Redis check ───────────────────────────────────────────────────────────────
echo [FIM] Checking Redis...
set REDIS_CLI=
memurai-cli ping >nul 2>&1 && set REDIS_CLI=memurai-cli
if not defined REDIS_CLI (
    redis-cli ping >nul 2>&1 && set REDIS_CLI=redis-cli
)
if not defined REDIS_CLI (
    echo [FIM] Redis is not running.
    echo.
    echo     Option 1 - Memurai ^(recommended^):
    echo       Download from https://www.memurai.com/
    echo       It installs as a Windows service and starts automatically.
    echo.
    echo     Option 2 - WSL2:
    echo       wsl --install
    echo       wsl -e bash -c "sudo apt-get install -y redis-server ^&^& sudo service redis-server start"
    echo.
    pause
    exit /b 1
)
echo [FIM] Redis OK ^(%REDIS_CLI%^)

:: ── Migrations ───────────────────────────────────────────────────────────────
echo [FIM] Running migrations...
"%VENV%\python.exe" manage.py migrate --run-syncdb --verbosity 0
if errorlevel 1 ( echo [FIM] Migration failed & pause & exit /b 1 )

:: ── Superuser + path sync + periodic tasks ───────────────────────────────────
echo [FIM] Running startup setup...
"%VENV%\python.exe" fim_setup.py
if errorlevel 1 ( echo [FIM] Setup failed & pause & exit /b 1 )

:: ── Flush stale Celery task queue ─────────────────────────────────────────────
echo [FIM] Flushing stale task queue...
%REDIS_CLI% DEL celery >nul 2>&1

:: ── Celery worker ─────────────────────────────────────────────────────────────
echo [FIM] Starting Celery worker...
start "FIM-Celery-Worker" /min cmd /c ^
    ""%VENV%\python.exe" -m celery -A fim_monitor worker ^
     --loglevel=info ^
     --logfile=logs\celery_worker.log ^
     --concurrency=1 ^
     --pool=solo"

:: ── Celery beat ───────────────────────────────────────────────────────────────
echo [FIM] Starting Celery beat...
start "FIM-Celery-Beat" /min cmd /c ^
    ""%VENV%\python.exe" -m celery -A fim_monitor beat ^
     --loglevel=info ^
     --logfile=logs\celery_beat.log ^
     --scheduler django_celery_beat.schedulers:DatabaseScheduler"

timeout /t 2 /nobreak >nul

:: ── Server ────────────────────────────────────────────────────────────────────
echo.
echo =============================================
echo   FIM Monitor running at http://localhost:8000
echo   Login: admin / admin123
echo   API:   http://localhost:8000/api/
echo   Logs:  %PROJ%logs\
echo   Press Ctrl+C to stop.
echo =============================================
echo.

set FIM_START_WATCHER=1
"%VENV%\daphne.exe" -b 127.0.0.1 -p 8000 fim_monitor.asgi:application

endlocal
