# Starts the API: applies pending migrations, then serves on http://127.0.0.1:8000
Set-Location "$PSScriptRoot\backend"
if (-not (Test-Path .venv)) {
  py -3.12 -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
}
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created backend\.env - edit DATABASE_URL to use Postgres/Supabase." }
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
