[CmdletBinding()]
param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Step([string]$Message) { Write-Host "`n==> $Message" -ForegroundColor Cyan }
function Run([string]$Command, [string[]]$Arguments) {
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Command failed with exit code $LASTEXITCODE." }
}
function New-RandomHex {
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([BitConverter]::ToString($bytes) -replace '-', '').ToLowerInvariant()
}
try {
    Step 'Checking prerequisites and hardware'
    $prerequisites = @{
        py = 'Python 3.12: https://www.python.org/downloads/'
        git = 'Git: https://git-scm.com/downloads/win'
        node = 'Node.js LTS: https://nodejs.org/en/download'
        'npm.cmd' = 'Node.js LTS: https://nodejs.org/en/download'
        docker = 'Docker Desktop: https://docs.docker.com/desktop/setup/install/windows-install/'
        ollama = 'Ollama: https://ollama.com/download/windows'
    }
    $missing = @($prerequisites.Keys | Where-Object { -not (Get-Command $_ -ErrorAction SilentlyContinue) })
    if ($missing.Count) {
        foreach ($name in $missing) { Write-Host $prerequisites[$name] }
        throw 'Install the missing prerequisites, then reopen PowerShell and run setup again.'
    }
    Run 'py' @('-3.12', '--version')
    Run 'git' @('--version')
    Run 'node' @('--version')
    Run 'npm.cmd' @('--version')
    Run 'docker' @('info', '--format', '{{.ServerVersion}}')
    Run 'docker' @('compose', 'version')
    $ram = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
    $disk = (Get-PSDrive -Name (Get-Location).Drive.Name).Free / 1GB
    Write-Host ('RAM: {0:N1} GiB; available disk: {1:N1} GiB' -f $ram, $disk)
    if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
        & nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
        if ($LASTEXITCODE -ne 0) { Write-Warning 'NVIDIA GPU information is unavailable.' }
    } else { Write-Host 'NVIDIA GPU not detected; local inference may use CPU.' }
    Write-Host 'The application container uses CPU PyTorch; Ollama chooses its available device.'
    if ($CheckOnly) { return }
    Step 'Configuring private local credentials'
    if (-not (Test-Path -LiteralPath '.env')) {
        $project = if ($env:COMPOSE_PROJECT_NAME) { $env:COMPOSE_PROJECT_NAME } else { ((Split-Path -Leaf $PSScriptRoot).ToLowerInvariant() -replace '[^a-z0-9_-]', '') }
        if (-not $project) { throw 'Cannot determine the Compose project name. Set COMPOSE_PROJECT_NAME explicitly.' }
        $volumes = & docker volume ls -q --filter 'label=com.docker.compose.volume=postgres_data' --filter "label=com.docker.compose.project=$project"
        if ($LASTEXITCODE -ne 0) { throw 'Could not inspect existing database volumes.' }
        if ($volumes) { throw 'A Compose PostgreSQL volume already exists. Restore its matching .env before setup; credentials must not be replaced.' }
        $password = New-RandomHex
        $token = New-RandomHex
        $content = Get-Content -Raw -LiteralPath '.env.example'
        $content = $content.Replace('POSTGRES_PASSWORD=local_dev_password', "POSTGRES_PASSWORD=$password")
        $content = $content.Replace('DATABASE_URL=postgresql+asyncpg://enterprise_ai:local_dev_password@127.0.0.1:5432/enterprise_ai', "DATABASE_URL=postgresql+asyncpg://enterprise_ai:${password}@127.0.0.1:5432/enterprise_ai")
        $content = $content.Replace('AGENT_USERS_JSON={}', "AGENT_USERS_JSON={'demo':'$token'}".Replace("'", '"'))
        [IO.File]::WriteAllText((Join-Path $PSScriptRoot '.env'), $content, [Text.UTF8Encoding]::new($false))
        Write-Host 'Created .env. Keep this file private and retain it with your database volume.'
    } else { Write-Host 'Existing .env retained without modification.' }
    Step 'Checking local models'
    $modelDir = Join-Path $PSScriptRoot 'models\paraphrase-multilingual-MiniLM-L12-v2'
    $needsEmbedding = -not ((Test-Path (Join-Path $modelDir 'config.json')) -and (Test-Path (Join-Path $modelDir 'model.safetensors')) -and (Test-Path (Join-Path $modelDir 'tokenizer.json')))
    $models = & ollama list
    if ($LASTEXITCODE -ne 0) { throw 'Ollama is not reachable. Start Ollama and retry.' }
    $needsLlm = -not ($models -match '^qwen3:4b\s')
    if ($needsEmbedding) {
        $answer = Read-Host 'Download multilingual MiniLM from Hugging Face (about 471 MB)? Type YES to consent'
        if ($answer -cne 'YES') { throw 'Embedding model is required. No model was downloaded; retry setup when ready.' }
    }
    if ($needsLlm) {
        $answer = Read-Host 'Download qwen3:4b with Ollama (about 2.5 GB)? Type YES to consent'
        if ($answer -cne 'YES') { throw 'Qwen3 is required. No LLM was downloaded; retry setup when ready.' }
        Run 'ollama' @('pull', 'qwen3:4b')
    }
    Step 'Building images and preparing local models'
    Run 'docker' @('compose', '--profile', 'app', 'build')
    $composeConfig = & docker compose --profile app config --format json
    if ($LASTEXITCODE -ne 0) { throw 'Could not read the Compose configuration.' }
    $backendImage = ($composeConfig | ConvertFrom-Json).services.backend.image
    New-Item -ItemType Directory -Force -Path 'models', 'artifacts' | Out-Null
    if ($needsEmbedding) {
        Run 'docker' @('run', '--rm', '-v', "${PSScriptRoot}\models:/app/models", $backendImage, 'python', '-m', 'app.nlp.download')
    }
    $classicExists = Test-Path 'artifacts\document_classifier.joblib'
    $neuralExists = Test-Path 'artifacts\neural_classifier.pt'
    if ($classicExists -xor $neuralExists) { throw 'Only one classifier exists. Back it up and resolve the incomplete artifacts manually before retrying.' }
    if (-not $classicExists) {
        Run 'docker' @('run', '--rm', '-v', "${PSScriptRoot}\models:/app/models:ro", '-v', "${PSScriptRoot}\artifacts:/app/artifacts", $backendImage, 'python', '-m', 'app.nlp.training')
    } else { Write-Host 'Existing classifiers retained.' }
    Step 'Starting platform'
    & (Join-Path $PSScriptRoot 'start.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Platform startup failed.' }
    if ($token) {
        $answer = Read-Host 'Copy the new sign-in token to the clipboard? Type YES to copy'
        if ($answer -ceq 'YES') {
            Set-Clipboard -Value $token
            Write-Host 'Token copied. Clear your clipboard after signing in.'
        }
    }
    Write-Host 'Open the workspace address above, sign in, then open Documents and choose Load Demo Workspace.'
    Write-Host 'After indexing, open Document Q&A and ask a question about the demo documents.'
} catch {
    Write-Error "Setup failed: $($_.Exception.Message)"
    exit 1
}
