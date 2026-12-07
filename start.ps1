[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Run([string[]]$Arguments) {
    & docker @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Docker command failed with exit code $LASTEXITCODE." }
}
try {
    if (-not (Test-Path '.env')) { throw 'Missing .env. Run setup.ps1 first.' }
    Write-Host 'Starting PostgreSQL and Qdrant...'
    Run @('compose', '--profile', 'app', 'up', '-d', '--wait', 'postgres', 'qdrant')
    Write-Host 'Applying database migrations...'
    Run @('compose', '--profile', 'app', 'run', '--rm', '--no-deps', 'backend', 'python', '-m', 'alembic', 'upgrade', 'head')
    Run @('compose', '--profile', 'app', 'up', '-d', 'backend', 'frontend', 'a2a')
    $ready = $false
    for ($i = 0; $i -lt 60; $i++) {
        try { $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 2; $ready = $true; break } catch { Start-Sleep -Seconds 2 }
    }
    if (-not $ready) { throw 'Backend did not become healthy. Inspect docker compose logs backend.' }
    $ui = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8080' -TimeoutSec 10
    if ($ui.StatusCode -ne 200) { throw 'Frontend health check failed.' }
    Write-Host 'Workspace: http://127.0.0.1:8080'
    Write-Host 'Swagger: http://127.0.0.1:8000/docs'
    Write-Host 'Sign in using a token from AGENT_USERS_JSON in your private .env file.'
    Write-Host 'Ollama must be running locally. Container inference uses CPU for embeddings.'
} catch { Write-Error "Start failed: $($_.Exception.Message)"; exit 1 }
