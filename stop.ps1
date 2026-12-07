[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
& docker compose --profile app --profile monitoring stop
if ($LASTEXITCODE -ne 0) { Write-Error 'Unable to stop Compose services. Check Docker Desktop.'; exit 1 }
Write-Host 'Services stopped. Docker volumes and local model files were preserved.'
