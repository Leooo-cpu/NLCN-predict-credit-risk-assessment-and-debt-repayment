[CmdletBinding()]
param(
    [ValidateSet('Auto', 'Local', 'Docker')][string]$Mode = 'Auto',
    [string]$Python,
    [switch]$TrainModel,
    [switch]$SkipUpdate,
    [switch]$CheckOnly,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$invocationDirectory = (Get-Location).ProviderPath
. (Join-Path $projectRoot 'scripts/local-runtime.ps1')
$stateDir = Join-Path $projectRoot 'reports/nlcn-updater'
$preflight = Join-Path $projectRoot 'scripts/update_preflight.py'
$environmentBefore = @{}
$updateLock = $null
$runtimeLock = $null

function Set-UpdateVariable([string]$Name, [string]$Value) {
    if (-not $environmentBefore.ContainsKey($Name)) {
        $environmentBefore[$Name] = [Environment]::GetEnvironmentVariable($Name, 'Process')
    }
    [Environment]::SetEnvironmentVariable($Name, $Value, 'Process')
}

function Invoke-Checked([string]$Program, [string[]]$Arguments, [string]$Failure) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw $Failure }
}

function Show-Step([int]$Number, [string]$Message) {
    Write-Host "[$Number/9] $Message" -ForegroundColor Cyan
}

function Get-CurrentBranch {
    $name = & $git symbolic-ref --quiet --short HEAD
    if ($LASTEXITCODE -eq 0) { return $name }
    return ''
}

function Update-Checkout([string]$Branch, [bool]$Dirty) {
    if ($SkipUpdate) { Write-Host '[BỎ QUA] Đã chọn cập nhật ngoại tuyến.'; return }
    & $git fetch --no-tags origin 'refs/heads/main:refs/remotes/origin/main'
    if ($LASTEXITCODE -ne 0) {
        Write-Warning 'Không đọc được origin/main. Kiểm tra kết nối và quyền Git. Tiếp tục với mã nguồn hiện có.'
        return
    }
    if ($Branch -ne 'main') {
        Write-Host '[BỎ QUA] Đang ở nhánh khác main. Chỉ kiểm tra phiên bản trên remote.'
        return
    }
    if ($Dirty) {
        Write-Warning 'Có thay đổi chưa commit. Giữ mã nguồn hiện tại. Khi sẵn sàng, lưu thay đổi rồi chạy lại.'
        return
    }
    $counts = (& $git rev-list --left-right --count 'HEAD...refs/remotes/origin/main') -split '\s+'
    if ($LASTEXITCODE -ne 0) { throw 'Không thể so sánh nhánh hiện tại với origin/main.' }
    if ([int]$counts[0] -gt 0) {
        Write-Warning 'main có commit cục bộ. Xem git log --left-right HEAD...origin/main trước khi đồng bộ.'
        return
    }
    if ([int]$counts[1] -eq 0) { Write-Host '[OK] main đã cập nhật.'; return }
    if ((Get-CurrentBranch) -ne 'main' -or (& $git status --porcelain)) {
        throw 'Nhánh hoặc working tree đã thay đổi trong lúc kiểm tra. Chạy lại sau khi ổn định trạng thái Git.'
    }
    Invoke-Checked $git @('pull', '--ff-only', '--no-rebase', 'origin', 'main') 'Không thể cập nhật fast-forward. Kiểm tra git status và lịch sử origin/main.'
}

function Get-LocalPython {
    $candidate = Resolve-LocalPython $Python $projectRoot $invocationDirectory
    if ($candidate) { return $candidate }
    if (Get-LocalVenvDirectories $projectRoot | Where-Object { Test-Path -LiteralPath $_ }) {
        throw 'Môi trường ảo hiện có thiếu chương trình Python. Sửa môi trường đó hoặc chọn -Python.'
    }
    $launcher = Find-LocalExecutable @('py.exe')
    $pythonOptions = @()
    if ($launcher) { $pythonOptions = @('-3') }
    else { $launcher = Find-LocalExecutable @('python.exe', 'python') }
    if (-not $launcher) { throw 'Cần cài Python 3.11 trở lên và thêm vào PATH.' }
    Invoke-Checked $launcher ($pythonOptions + @('-c', 'import sys; sys.exit(sys.version_info < (3, 11))')) 'Cần Python 3.11 trở lên.'
    Invoke-Checked $launcher ($pythonOptions + @('-m', 'venv', '.venv')) 'Không tạo được môi trường Python. Kiểm tra quyền ghi và gói venv.'
    return (Resolve-LocalPython '' $projectRoot $invocationDirectory)
}

function Update-LocalDependencies([string]$Interpreter, [string]$Npm) {
    $requirements = @('backend/requirements.txt', 'ml-service/requirements.txt')
    $probe = @'
from importlib.metadata import PackageNotFoundError, version
from importlib.metadata import requires
from pathlib import Path
import sys
try:
    from packaging.requirements import Requirement
    for file in sys.argv[1:]:
        for line in Path(file).read_text(encoding='utf-8').splitlines():
            row = line.split('#', 1)[0].strip()
            if row:
                requested = Requirement(row)
                if requested.marker and not requested.marker.evaluate():
                    continue
                if not requested.specifier.contains(version(requested.name)):
                    sys.exit(1)
                for extra in requested.extras:
                    for dependency in map(Requirement, requires(requested.name) or []):
                        if dependency.marker and not dependency.marker.evaluate({'extra': extra}):
                            continue
                        if not dependency.specifier.contains(version(dependency.name)):
                            sys.exit(1)
except (PackageNotFoundError, ImportError):
    sys.exit(1)
'@
    & $Interpreter -c $probe @requirements
    $changed = $false
    if ($LASTEXITCODE -ne 0) {
        Invoke-Checked $Interpreter @('-m', 'pip', 'install', '-r', $requirements[0], '-r', $requirements[1]) 'Cài thư viện Python thất bại. Kiểm tra pip và mạng.' | Out-Host
        $changed = $true
    } else { Write-Host '[BỎ QUA] Các phiên bản thư viện Python đã khớp.' }
    $fingerprint = ((Get-FileHash -LiteralPath 'frontend/package.json', 'frontend/package-lock.json').Hash) -join ':'
    $stamp = Join-Path $stateDir 'frontend-lock.sha'
    $vite = 'frontend/node_modules/vite/bin/vite.js'
    if ((Test-Path -LiteralPath $vite) -and (Test-Path -LiteralPath $stamp) -and
        (Get-Content -LiteralPath $stamp -Raw).Trim() -eq $fingerprint) {
        Write-Host '[BỎ QUA] Dependency Frontend đã khớp lockfile.'
    } else {
        Invoke-Checked $Npm @('--prefix', 'frontend', 'ci', '--no-audit', '--no-fund') 'Cài dependency Frontend thất bại. Kiểm tra mạng, bộ nhớ đệm npm và package-lock.json.' | Out-Host
        Set-Content -LiteralPath $stamp -Value $fingerprint -Encoding ASCII
        $changed = $true
    }
    return $changed
}

function Invoke-Preflight([string]$Service, [string[]]$Arguments) {
    if ($Mode -eq 'Docker') {
        $mount = "${preflight}:/tmp/nlcn-update-preflight.py:ro"
        $backupMount = "${stateDir}:/nlcn-updater"
        & $docker @compose run --rm --no-deps -T -v $mount -v $backupMount $Service python -X utf8 /tmp/nlcn-update-preflight.py @Arguments
    } else {
        Push-Location (Join-Path $projectRoot $Service)
        try { & $interpreter -X utf8 $preflight @Arguments }
        finally { Pop-Location }
    }
    $script:preflightCode = $LASTEXITCODE
}

function Train-NewModel {
    $version = 'home-credit-nlcn-' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffffffZ')
    Write-Host "Đang huấn luyện phiên bản $version."
    if ($Mode -eq 'Docker') {
        Invoke-Checked $docker ($compose + @('run','--rm','--no-deps','-T','ml-service','python','-m','training.train','--mode','train','--version',$version)) 'Huấn luyện thất bại. Kiểm tra dataset và nhật ký.' | Out-Null
        Invoke-Checked $docker ($compose + @('run','--rm','--no-deps','-T','ml-service','python','-m','training.activate','--version',$version)) 'Phiên bản mới chưa vượt qua bước xác minh hoặc kích hoạt.' | Out-Null
    } else {
        Push-Location (Join-Path $projectRoot 'ml-service')
        try {
            $trainFile = Join-Path $PWD 'training/train.py'
            Invoke-Checked $interpreter @($trainFile, '--mode', 'train', '--version', $version) 'Huấn luyện thất bại. Kiểm tra dataset và nhật ký.' | Out-Null
            $activation = "import sys; sys.path.insert(0, '.'); from training.activate import verify_and_activate; verify_and_activate(sys.argv[1])"
            Invoke-Checked $interpreter @('-c', $activation, $version) 'Phiên bản mới chưa vượt qua bước xác minh hoặc kích hoạt.'
        } finally { Pop-Location }
    }
}

function Get-ComposeUrl([string]$Service, [string]$Port) {
    $binding = & $docker @compose port $Service $Port
    if ($LASTEXITCODE -ne 0 -or "$binding" -notmatch ':(\d+)$') { throw "Không tìm thấy cổng công bố của $Service." }
    return "http://127.0.0.1:$($Matches[1])"
}

Push-Location $projectRoot
try {
    if ($TrainModel -and $CheckOnly) { throw 'Chọn -TrainModel để huấn luyện hoặc -CheckOnly để chỉ kiểm tra.' }
    $git = Find-LocalExecutable @('git.exe', 'git')
    if (-not $git) { throw 'Không tìm thấy Git trên PATH.' }
    Show-Step 1 'Kiểm tra Git'
    $branch = Get-CurrentBranch
    $status = & $git status --porcelain
    if ($LASTEXITCODE -ne 0) { throw 'Mở Terminal trong repository NLCN rồi chạy lại.' }
    Write-Host "Nhánh: $(if ($branch) { $branch } else { 'HEAD tách rời' })."
    if ($status) { Write-Warning 'Working tree có thay đổi cục bộ.' }
    $null = New-Item -ItemType Directory -Path $stateDir -Force
    try { $updateLock = [IO.File]::Open((Join-Path $stateDir 'update.lock'), 'OpenOrCreate', 'ReadWrite', 'None') }
    catch [IO.IOException] { throw 'Một phiên cập nhật NLCN khác đang chạy trong checkout này.' }

    Show-Step 2 'Cập nhật mã nguồn'
    Update-Checkout $branch ([bool]$status)
    $sourceRevision = & $git rev-parse HEAD
    $sourceStamp = Join-Path $stateDir 'local-revision.txt'
    $runtimeLock = Lock-LocalRuntime
    $docker = Find-LocalDocker
    $compose = @(Get-NlcnComposeArguments $projectRoot)
    $localRecord = Get-RunningLocalState 'backend'
    $frontendRecord = Get-RunningLocalState 'frontend'
    $mlRecord = Get-RunningLocalState 'ml-service'
    $localRunning = $localRecord -or $frontendRecord -or $mlRecord
    if ($Mode -eq 'Auto') {
        $containers = if ($docker -and -not $localRunning -and (Test-LocalDockerEngine $docker)) {
            Get-RunningNlcnContainers $docker $compose
        }
        $Mode = if ($containers) { 'Docker' } else { 'Local' }
    }
    $dataDirectory = if ($env:HOME_CREDIT_DATA_DIR) { [IO.Path]::GetFullPath($env:HOME_CREDIT_DATA_DIR) }
        else { [IO.Path]::GetFullPath((Join-Path $projectRoot '../home-credit-default-risk')) }
    Set-UpdateVariable 'HOME_CREDIT_DATA_DIR' $dataDirectory
    Set-UpdateVariable 'PYTHONUTF8' '1'

    Show-Step 3 "Kiểm tra môi trường ($Mode)"
    if ($Mode -eq 'Docker') {
        if (-not $docker) { throw 'Chưa tìm thấy Docker. Khởi động Docker Desktop hoặc dùng -Mode Local.' }
        if ($localRunning -and -not $CheckOnly) { throw 'Dừng các dịch vụ Local bằng stop-local.ps1 trước khi chạy stack Docker.' }
        Wait-LocalDockerEngine $docker
        Invoke-Checked $docker @('compose','version') 'Cần Docker Compose v2.'
        if (Test-Path -LiteralPath $dataDirectory -PathType Container) {
            $compose += @('-f','docker-compose.home-credit.yml')
        }
        $configText = & $docker @compose config --format json
        if ($LASTEXITCODE -ne 0) { throw 'Kiểm tra cấu hình Docker Compose và tệp .env.' }
        $config = ($configText -join [Environment]::NewLine) | ConvertFrom-Json
        if (-not $config.services.'ml-service'.environment.ML_TRAINING_TOKEN) {
            $tokenPath = Join-Path $stateDir 'docker-token.local'
            if (-not (Test-Path -LiteralPath $tokenPath)) {
                $random = [Security.Cryptography.RandomNumberGenerator]::Create()
                $bytes = New-Object byte[] 32
                try { $random.GetBytes($bytes) } finally { $random.Dispose() }
                [IO.File]::WriteAllText($tokenPath, [Convert]::ToBase64String($bytes))
            }
            Set-UpdateVariable 'ML_TRAINING_TOKEN' ([IO.File]::ReadAllText($tokenPath).Trim())
        }
    } else {
        $interpreter = Get-LocalPython
        $node = Find-LocalExecutable @('node.exe', 'node')
        $npm = Find-LocalExecutable @('npm.cmd', 'npm.exe', 'npm')
        if (-not $node -or -not $npm) { throw 'Không tìm thấy Node.js hoặc npm trên PATH.' }
        Invoke-Checked $node @('-e', "if (+process.versions.node.split('.')[0] < 20) process.exit(1)") 'Cần Node.js 20 trở lên.'
        if (-not $env:ARTIFACT_DIR) { Set-UpdateVariable 'ARTIFACT_DIR' (Join-Path $projectRoot 'ml-service/artifacts') }
        else { Set-UpdateVariable 'ARTIFACT_DIR' ([IO.Path]::GetFullPath($env:ARTIFACT_DIR)) }
    }

    Show-Step 4 'Cập nhật thư viện'
    if ($Mode -eq 'Docker') {
        Invoke-Checked $docker ($compose + @('build','ml-service','backend','frontend')) 'Docker build thất bại. Kiểm tra daemon và kết nối tải image hoặc dependency.'
    } else {
        $dependenciesChanged = Update-LocalDependencies $interpreter $npm
    }

    Show-Step 5 'Kiểm tra dataset Home Credit'
    Write-Host "Thư mục dataset $dataDirectory"
    $dataArguments = @('dataset')
    if ($TrainModel) { $dataArguments += '--require-dataset' }
    Invoke-Preflight 'ml-service' $dataArguments
    if ($preflightCode -ne 0) { throw 'Dataset chưa sẵn sàng. Kiểm tra hai CSV và thử lại.' }

    Show-Step 6 'Kiểm tra mô hình ML'
    if ($TrainModel) { Train-NewModel }
    Invoke-Preflight 'ml-service' @('model')
    if ($preflightCode -ne 0) { throw 'Chưa có mô hình hợp lệ. Xem hướng dẫn huấn luyện ở trên.' }

    Show-Step 7 'Kiểm tra và cập nhật Database'
    if ($Mode -eq 'Docker') {
        if ($CheckOnly) { Write-Host '[BỎ QUA] Không khởi động database Docker ở chế độ chỉ kiểm tra.' }
        else {
            $postgresPort = $config.services.postgres.ports | Where-Object target -eq 5432 | Select-Object -First 1
            $postgresId = Start-NlcnPostgres $docker $compose $postgresPort.published
            $deadline = [DateTime]::UtcNow.AddSeconds(120)
            do {
                $health = & $docker inspect --format '{{.State.Health.Status}}' $postgresId
                if ($LASTEXITCODE -ne 0) { throw 'Không đọc được trạng thái PostgreSQL Docker.' }
                if ($health -eq 'healthy') { break }
                Start-Sleep -Seconds 2
            } while ([DateTime]::UtcNow -lt $deadline)
            if ($health -ne 'healthy') { throw 'PostgreSQL Docker chưa sẵn sàng.' }
            Invoke-Preflight 'backend' @('database','--apply','--backup-dir','/nlcn-updater/backups')
            if ($preflightCode -ne 0) { throw 'Database Docker chưa sẵn sàng.' }
        }
    } else {
        $null = Initialize-LocalDatabase $interpreter $projectRoot -CheckOnly:$CheckOnly
        $dbArguments = @('database')
        if ($localRecord.database) { $dbArguments += @('--expected-target', $localRecord.database) }
        if (-not $CheckOnly) { $dbArguments += @('--apply','--backup-dir',(Join-Path $stateDir 'backups')) }
        Invoke-Preflight 'backend' $dbArguments
        if ($preflightCode -ne 0) { throw 'Database đã cấu hình chưa sẵn sàng.' }
    }

    Show-Step 8 'Khởi chạy dịch vụ'
    if ($CheckOnly) {
        Write-Host '[BỎ QUA] Chế độ chỉ kiểm tra.'
    } elseif ($Mode -eq 'Docker') {
        Invoke-Checked $docker ($compose + @('up','-d','--no-build','--no-deps','--wait','--wait-timeout','240','ml-service','backend','frontend')) 'Stack Docker chưa sẵn sàng. Kiểm tra docker compose ps và logs.'
        $frontendUrl = Get-ComposeUrl 'frontend' '80'
        $backendUrl = Get-ComposeUrl 'backend' '8000'
        $mlUrl = Get-ComposeUrl 'ml-service' '8001'
    } else {
        $localPorts = @{
            BackendPort = if ($localRecord) { $localRecord.port } else { 18010 }
            MLPort = if ($mlRecord) { $mlRecord.port } else { 18011 }
            FrontendPort = if ($frontendRecord) { $frontendRecord.port } else { 15173 }
        }
        $knownRevision = if (Test-Path -LiteralPath $sourceStamp) { (Get-Content -LiteralPath $sourceStamp -Raw).Trim() }
        if ($localRunning -and ($dependenciesChanged -or $sourceRevision -ne $knownRevision)) {
            & (Join-Path $projectRoot 'stop-local.ps1') -RuntimeLock $runtimeLock
        }
        & (Join-Path $projectRoot 'start-local.ps1') -Python $interpreter @localPorts -NoBrowser -RuntimeLock $runtimeLock
        $frontendUrl = "http://127.0.0.1:$($localPorts.FrontendPort)"
        $backendUrl = "http://127.0.0.1:$($localPorts.BackendPort)"
        $mlUrl = "http://127.0.0.1:$($localPorts.MLPort)"
    }

    Show-Step 9 'Kiểm tra trạng thái hệ thống'
    if ($CheckOnly) { Write-Host '[OK] Đã hoàn tất các bước kiểm tra đã chọn.' }
    else {
        $modelHealth = Invoke-RestMethod "$mlUrl/health" -TimeoutSec 10
        $backendHealth = Invoke-RestMethod "$backendUrl/health" -TimeoutSec 10
        $frontendHealth = Invoke-WebRequest "$frontendUrl/" -UseBasicParsing -TimeoutSec 10
        if (-not $modelHealth.model_ready -or $modelHealth.service -ne 'ml-service' -or
            $backendHealth.status -ne 'ok' -or $frontendHealth.StatusCode -ne 200) {
            throw 'Ít nhất một dịch vụ chưa qua kiểm tra trạng thái.'
        }
        if ($Mode -eq 'Local') { Set-Content -LiteralPath $sourceStamp -Value $sourceRevision -Encoding ASCII }
        Write-Host "[OK] Giao diện $frontendUrl"
        Write-Host "[OK] Swagger $backendUrl/docs"
        Write-Host "[OK] Mô hình $($modelHealth.model_version) · $mlUrl"
        if (-not $NoBrowser) { Start-Process $frontendUrl }
    }
} catch {
    throw "Cập nhật NLCN thất bại. $($_.Exception.Message)"
} finally {
    if ($runtimeLock) { $runtimeLock.Dispose() }
    if ($updateLock) { $updateLock.Dispose() }
    foreach ($key in $environmentBefore.Keys) {
        [Environment]::SetEnvironmentVariable($key, $environmentBefore[$key], 'Process')
    }
    Pop-Location
}
