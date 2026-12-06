$runtimeDir = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../reports/nlcn-local-runtime'))

function Find-LocalExecutable([string[]]$Names) {
    foreach ($name in $Names) {
        foreach ($command in @(Get-Command -Name $name -CommandType Application -All -ErrorAction SilentlyContinue)) {
            if ($command.Path -and (Test-Path -LiteralPath $command.Path -PathType Leaf)) {
                return (Get-Item -LiteralPath $command.Path).FullName
            }
        }
    }
}

function Get-LocalVenvDirectories([string]$Repository) {
    foreach ($name in '.venv', 'ml-service/.venv', 'ml-service.venv') {
        Join-Path $Repository $name
    }
}

function Resolve-LocalPython([string]$Requested, [string]$Repository, [string]$InvocationDirectory) {
    if ($Requested) {
        if ([IO.Path]::IsPathRooted($Requested) -or $Requested -match '[/\\]') {
            # Use the caller's PowerShell location, which can differ from the process directory.
            $resolved = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath(
                $(if ([IO.Path]::IsPathRooted($Requested)) { $Requested } else { Join-Path $InvocationDirectory $Requested })
            )
            if (-not (Test-Path -LiteralPath $resolved -PathType Leaf)) {
                throw "Không tìm thấy Python tại '$resolved'. Kiểm tra đường dẫn -Python, ví dụ .\ml-service\.venv\Scripts\python.exe."
            }
            $candidates = @((Get-Item -LiteralPath $resolved).FullName)
        } else {
            $candidates = @(Find-LocalExecutable @($Requested))
            if (-not $candidates.Count) { throw "Không tìm thấy '$Requested' trên PATH." }
        }
    } else {
        $candidates = @(Get-LocalVenvDirectories $Repository | ForEach-Object { Join-Path $_ 'Scripts/python.exe' } |
            Where-Object { Test-Path -LiteralPath $_ -PathType Leaf })
    }

    foreach ($candidate in $candidates) {
        try {
            & $candidate -c 'import sys; sys.exit(sys.version_info < (3, 11))' | Out-Null
            if ($LASTEXITCODE -eq 0) { return $candidate }
        } catch {
            Write-Warning "Không thể chạy '$candidate'. $($_.Exception.Message)"
            continue
        }
        Write-Warning "Python không khởi chạy được hoặc cũ hơn 3.11 tại '$candidate'."
    }
    if ($candidates.Count) { throw 'Sửa môi trường Python hiện có hoặc truyền -Python với đường dẫn đến Python 3.11 trở lên.' }
}

function Lock-LocalRuntime {
    New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
    try {
        [IO.File]::Open((Join-Path $runtimeDir 'runtime.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    } catch [IO.IOException] {
        throw 'Another NLCN start or stop command is running.'
    }
}

function Get-LocalProcess($record) {
    $process = Get-Process -Id $record.pid -ErrorAction SilentlyContinue
    if ($process -and $process.StartTime.ToUniversalTime().Ticks.ToString() -eq $record.startedAt) {
        $process
    }
}

function Stop-LocalService($record) {
    if (Get-LocalProcess $record) {
        # The Windows venv launcher may spawn a child inside the same process tree.
        & taskkill.exe /PID $record.pid /T /F | Out-Null
        if ($LASTEXITCODE -ne 0 -and (Get-LocalProcess $record)) {
            throw "Could not stop $($record.name) (PID $($record.pid))."
        }
    }
}

function Get-LocalState($name) {
    $path = Join-Path $runtimeDir "$name.json"
    if (Test-Path -LiteralPath $path) {
        Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
    }
}

function Clear-LocalState($name) {
    $path = Join-Path $runtimeDir "$name.json"
    if (Test-Path -LiteralPath $path) {
        Set-Content -LiteralPath $path -Value 'null' -Encoding UTF8
    }
}
