[CmdletBinding()]
param(
    [ValidateRange(1, 65535)][int]$BackendPort = 18010,
    [ValidateRange(1, 65535)][int]$MLPort = 18011,
    [ValidateRange(1, 65535)][int]$FrontendPort = 15173,
    [string]$Python,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts/local-runtime.ps1')

$frontendUrl = "http://127.0.0.1:$FrontendPort"
$backendUrl = "http://127.0.0.1:$BackendPort"
$mlUrl = "http://127.0.0.1:$MLPort"
if (-not $Python) {
    $Python = Join-Path $PSScriptRoot 'ml-service/.venv/Scripts/python.exe'
    $sharedPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
    if (Test-Path -LiteralPath $sharedPython -PathType Leaf) { $Python = $sharedPython }
}
$Python = [IO.Path]::GetFullPath($Python)
$artifacts = if ($env:ARTIFACT_DIR) { [IO.Path]::GetFullPath($env:ARTIFACT_DIR) } else { Join-Path $PSScriptRoot 'ml-service/artifacts' }
$vite = Join-Path $PSScriptRoot 'frontend/node_modules/vite/bin/vite.js'
if (@($BackendPort, $MLPort, $FrontendPort | Select-Object -Unique).Count -ne 3) {
    throw 'Backend, ML and frontend ports must be different.'
}

function Wait-LocalService($service, $record) {
    $deadline = [DateTime]::UtcNow.AddSeconds(45)
    do {
        if (-not (Get-LocalProcess $record)) { break }
        try {
            $response = Invoke-WebRequest -Uri $service.health -UseBasicParsing -TimeoutSec 2
            if ($service.name -eq 'frontend') {
                if ($response.StatusCode -eq 200 -and $response.Content.Contains('/src/main.tsx')) { return }
            } else {
                $health = $response.Content | ConvertFrom-Json
                if ($health.status -eq 'ok' -and $health.service -eq $service.name -and
                    ($service.name -ne 'ml-service' -or $health.model_ready -eq $true)) {
                    return
                }
            }
        } catch {
            # Listener may still be starting.
        }
        Start-Sleep -Milliseconds 400
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "$($service.name) did not become ready at $($service.health). See $runtimeDir."
}

$runtimeLock = Lock-LocalRuntime
$started = @()
$environment = @{
    ARTIFACT_DIR = $artifacts
    ML_SERVICE_URL = $mlUrl
    VITE_API_BASE_URL = $backendUrl
    CORS_ORIGINS = $frontendUrl
    PYTHONUTF8 = '1'
    OMP_NUM_THREADS = '4'
    OPENBLAS_NUM_THREADS = '4'
    HOME_CREDIT_DATA_DIR = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../home-credit-default-risk'))
}
if ($env:HOME_CREDIT_DATA_DIR) {
    if ([IO.Path]::IsPathRooted($env:HOME_CREDIT_DATA_DIR)) {
        $environment.HOME_CREDIT_DATA_DIR = $env:HOME_CREDIT_DATA_DIR
    } else {
        $environment.HOME_CREDIT_DATA_DIR = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot $env:HOME_CREDIT_DATA_DIR))
    }
}
$previous = @{}
try {
    $trainingToken = $null
    if ([string]::IsNullOrWhiteSpace($trainingToken)) {
        $tokenPath = Join-Path $runtimeDir 'training-token.local'
        if (Test-Path -LiteralPath $tokenPath -PathType Leaf) {
            $trainingToken = [IO.File]::ReadAllText($tokenPath).Trim()
        }
        if ([string]::IsNullOrWhiteSpace($trainingToken)) {
            $tokenBytes = New-Object byte[] 32
            $random = [Security.Cryptography.RandomNumberGenerator]::Create()
            try { $random.GetBytes($tokenBytes) } finally { $random.Dispose() }
            $trainingToken = [Convert]::ToBase64String($tokenBytes)
            [IO.File]::WriteAllText($tokenPath, $trainingToken)
        }
    }
    $environment.ML_TRAINING_TOKEN = $trainingToken
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'Missing the project Python interpreter. Prepare the project Python environment first.'
    }
    $checkDatabase = @'
import sqlite3
from pathlib import Path
import sys

import fastapi, uvicorn, sqlalchemy, sklearn, joblib, pandas, xgboost, httpx, multipart
from jose import jwt
sys.path.insert(0, str(Path.cwd()))
from app.config import get_settings
from sqlalchemy.engine import make_url

assert sys.version_info >= (3, 11), 'Use Python 3.11 or later'
url = make_url(get_settings().database_url)
if url.get_backend_name() == 'sqlite':
    path = Path(url.database or ':memory:')
    if path.is_file():
        with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as db:
            assert db.execute('PRAGMA quick_check').fetchone() == ('ok',), 'SQLite integrity check failed'
    print(f'SQLite {path.resolve()}')
elif url.get_backend_name() == 'postgresql':
    engine = sqlalchemy.create_engine(url, connect_args={'connect_timeout': 5})
    with engine.connect() as db:
        db.execute(sqlalchemy.text('SELECT 1'))
    engine.dispose()
    print(f'PostgreSQL {url.host}:{url.port or 5432}/{url.database}')
else:
    raise ValueError('NLCN supports SQLite and PostgreSQL')
'@
    Push-Location (Join-Path $PSScriptRoot 'backend')
    try {
        $databaseTarget = & $python -c $checkDatabase
        if ($LASTEXITCODE -ne 0) { throw 'Python dependencies or the configured NLCN database failed validation.' }
    } finally {
        Pop-Location
    }

    $node = (Get-Command node.exe -CommandType Application).Source
    & $node -e "if (+process.versions.node.split('.')[0] < 20) process.exit(1)"
    if ($LASTEXITCODE -ne 0) { throw 'Use Node.js 20 or later.' }
    if (-not (Test-Path -LiteralPath $vite -PathType Leaf)) { throw 'Missing frontend dependencies. Run npm ci in frontend.' }
    $legacyManifest = Join-Path $artifacts 'active_model.json'
    $deploymentState = Join-Path $artifacts 'deployment_state.sqlite3'
    if (-not (Test-Path -LiteralPath $legacyManifest -PathType Leaf) -and
        -not (Test-Path -LiteralPath $deploymentState -PathType Leaf)) {
        throw "Chưa có trạng thái mô hình đã kích hoạt tại $artifacts."
    }

    $services = @(
        @{ name = 'ml-service'; port = $MLPort; health = "$mlUrl/health"; dir = 'ml-service'; exe = $python;
           args = "-m uvicorn app.main:app --host 127.0.0.1 --port $MLPort" }
        @{ name = 'backend'; port = $BackendPort; health = "$backendUrl/health"; dir = 'backend'; exe = $python;
           args = "-m uvicorn app.main:app --host 127.0.0.1 --port $BackendPort" }
        @{ name = 'frontend'; port = $FrontendPort; health = "$frontendUrl/"; dir = 'frontend'; exe = $node;
           args = ('"{0}" --host 127.0.0.1 --port {1} --strictPort' -f $vite, $FrontendPort) }
    )
    $managed = @{}
    $listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    foreach ($service in $services) {
        $record = Get-LocalState $service.name
        if ($record -and (Get-LocalProcess $record)) {
            if ($record.port -ne $service.port -or $record.backendPort -ne $BackendPort -or $record.mlPort -ne $MLPort) {
                throw 'NLCN is running with different ports. Run stop-local.ps1 first.'
            }
            if ($service.name -eq 'backend' -and $record.database -ne $databaseTarget) {
                throw 'The Backend database setting changed. Run stop-local.ps1 before restarting.'
            }
            if ($service.name -eq 'ml-service' -and $record.artifactDirectory -and $record.artifactDirectory -ne $artifacts) {
                throw 'The ML artifact directory changed. Run stop-local.ps1 before restarting.'
            }
            $managed[$service.name] = $record
        } else {
            if ($listeners.Port -contains $service.port) {
                throw "Port $($service.port) is already in use by an unmanaged process ($($service.name))."
            }
            Clear-LocalState $service.name
        }
    }

    foreach ($key in $environment.Keys) {
        $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
        [Environment]::SetEnvironmentVariable($key, $environment[$key], 'Process')
    }
    foreach ($service in $services) {
        if ($service.name -eq 'frontend') {
            [Environment]::SetEnvironmentVariable('ML_TRAINING_TOKEN', $null, 'Process')
        }
        $record = $managed[$service.name]
        if (-not $record) {
            $launch = @{
                FilePath = $service.exe; ArgumentList = $service.args; PassThru = $true; WindowStyle = 'Hidden'
                WorkingDirectory = Join-Path $PSScriptRoot $service.dir
                RedirectStandardOutput = Join-Path $runtimeDir "$($service.name).out.log"
                RedirectStandardError = Join-Path $runtimeDir "$($service.name).err.log"
            }
            $process = Start-Process @launch
            $record = [pscustomobject]@{
                name = $service.name; pid = $process.Id; startedAt = $process.StartTime.ToUniversalTime().Ticks.ToString()
                port = $service.port; backendPort = $BackendPort; mlPort = $MLPort
                database = $(if ($service.name -eq 'backend') { $databaseTarget })
                artifactDirectory = $(if ($service.name -eq 'ml-service') { $artifacts })
            }
            $started += $record
            $record | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runtimeDir "$($service.name).json") -Encoding UTF8
        }
        Wait-LocalService $service $record
    }
    $model = Invoke-RestMethod -Uri "$mlUrl/model/info" -TimeoutSec 5
    Write-Host "NLCN ready. Frontend $frontendUrl | Backend $backendUrl | ML $mlUrl ($($model.version))"
    Write-Host "Backend database $databaseTarget"
} catch {
    foreach ($record in $started) {
        try {
            Stop-LocalService $record
            Clear-LocalState $record.name
        } catch {
            Write-Warning $_.Exception.Message
        }
    }
    throw
} finally {
    foreach ($key in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process')
    }
    $runtimeLock.Dispose()
}

if (-not $NoBrowser) { Start-Process $frontendUrl }
