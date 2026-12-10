# Scripts from package.json. Usage: .\tasks.ps1 dev
param([ValidateSet("dev", "test", "lint", "format", "migrate", "load", "celery")][string]$task = "dev")
$bin = Join-Path $PSScriptRoot ".venv\Scripts"
Set-Location $PSScriptRoot
switch ($task) {
    "dev"     { & "$bin\uvicorn.exe" app.main:app --reload --reload-dir app }
    "test"    { & "$bin\pytest.exe" --cov=app --cov-report=term-missing }
    "lint"    { & "$bin\ruff.exe" check .; & "$bin\mypy.exe" app }
    "format"  { & "$bin\ruff.exe" format .; & "$bin\ruff.exe" check --fix . }
    "migrate" { & "$bin\alembic.exe" upgrade head }
    "celery"  { & "$bin\celery.exe" -A app.workers.celery_app worker --loglevel=info --pool=solo }
    "load"    { & "$bin\locust.exe" -f loadtest\locustfile.py --host http://127.0.0.1:8000 }
}
