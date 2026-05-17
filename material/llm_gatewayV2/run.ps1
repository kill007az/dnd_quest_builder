# run.ps1 — Windows PowerShell equivalent of run.sh.
#
# Same behaviour: create a local .venv if missing, install requirements,
# then `python main.py`. The FastAPI app reads ../.env for provider keys
# and listens on $env:GATEWAY_V2_PORT (default 8100).
#
# Usage:
#   cd material\llm_gatewayV2
#   .\run.ps1
#
# Or skip the local venv entirely and use the project's existing uv venv:
#   (from project root)
#   python -m uv run --directory material\llm_gatewayV2 python main.py

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path .venv)) {
    Write-Host "Creating .venv..." -ForegroundColor Cyan
    python -m venv .venv
    Write-Host "Installing requirements..." -ForegroundColor Cyan
    & .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt
}

Write-Host "Starting llm_gatewayV2 on port $($env:GATEWAY_V2_PORT ?? '8100')..." -ForegroundColor Green
& .\.venv\Scripts\python.exe main.py
