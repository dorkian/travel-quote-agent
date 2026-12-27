@echo off
rem Read new mail once. Run it by hand or with Task Scheduler (see docs\install.md). Sends nothing.
setlocal
cd /d "%~dp0.."
set PYTHONUTF8=1
if not exist .env (echo No .env file: run scripts\setup.bat first. & exit /b 1)
if not exist logs mkdir logs

call :run > logs\last.log 2>&1
set RESULT=%errorlevel%
type logs\last.log
type logs\last.log >> logs\fetch.log
exit /b %RESULT%

:run
echo %date% %time%
docker compose up -d --wait db || exit /b 1
uv run --env-file .env python -m tqa fetch || exit /b 1
uv run --env-file .env python -m tqa report || exit /b 1
exit /b 0
