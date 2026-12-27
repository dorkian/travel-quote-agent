@echo off
rem One-time setup on Windows. Safe to run again: it never overwrites .env.
setlocal
cd /d "%~dp0.."
set PYTHONUTF8=1

for %%t in (docker ollama uv) do (
  where %%t >nul 2>&1 || (echo Please install %%t first ^(see docs\install.md^). & exit /b 1)
)
docker info >nul 2>&1 || (echo Start Docker Desktop, then run this again. & exit /b 1)
ollama list >nul 2>&1 || (echo Start Ollama, then run this again. & exit /b 1)

ollama pull qwen2.5:7b || exit /b 1
ollama pull nomic-embed-text || exit /b 1
uv sync || exit /b 1
docker compose up -d --wait db || exit /b 1
uv run python -m tqa ingest || exit /b 1

if not exist .env (
  copy .env.example .env >nul
  echo Now open .env and fill in TQA_IMAP_USER and TQA_IMAP_PASSWORD.
)
echo Setup finished. Run scripts\start.bat to read new mail.
