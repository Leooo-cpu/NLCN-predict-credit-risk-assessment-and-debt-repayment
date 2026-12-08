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

function Lock-LocalRuntime([IO.FileStream]$ExistingLock) {
    $path = Join-Path $runtimeDir 'runtime.lock'
    if ($ExistingLock) {
        if (-not $ExistingLock.CanWrite -or $ExistingLock.Name -ne $path) { throw 'Invalid NLCN runtime lock.' }
        return $ExistingLock
    }
    New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
    try {
        [IO.File]::Open($path, 'OpenOrCreate', 'ReadWrite', 'None')
    } catch [IO.IOException] {
        throw 'Another NLCN start, stop or update command is running.'
    }
}

function Get-LocalProcessStartTicks($process) {
    try {
        $startTime = $process.StartTime
        if ($null -ne $startTime -and -not $process.HasExited) {
            return $startTime.ToUniversalTime().Ticks
        }
    } catch {
        # An exited or inaccessible process cannot establish ownership.
    }
}

function Get-LocalProcess($record, [switch]$HoldHandle) {
    if ($null -eq $record) { return }
    $processId = 0
    $ticks = 0L
    if (-not ([int]::TryParse([string]$record.pid, [ref]$processId)) -or $processId -le 0 -or
        -not ([long]::TryParse([string]$record.startedAt, [ref]$ticks)) -or $ticks -le 0) { return }
    $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
    if (-not $process) { return }
    $owned = $false
    try {
        # Pin the process before checking its identity when the caller intends to stop it.
        if ($HoldHandle) { $null = $process.Handle }
        $owned = (Get-LocalProcessStartTicks $process) -eq $ticks -and
            (-not $record.executable -or $record.executable -eq $process.Path)
        if ($owned) { return $process }
    } catch {
        # Process details can become unavailable between lookup and validation.
    } finally {
        if (-not $owned) { $process.Dispose() }
    }
}

function Add-LocalChildProcesses($parent, $snapshot, $tree) {
    $parentTicks = Get-LocalProcessStartTicks $parent
    if (-not $parentTicks) { return }
    foreach ($entry in $snapshot[$parent.Id]) {
        if ($null -eq $entry.CreationDate) { continue }
        $childTicks = $entry.CreationDate.ToUniversalTime().Ticks
        # WMI timestamps have microsecond precision. Check both the parent relationship
        # and the creation time of the child after acquiring its process handle.
        if ($childTicks -lt ($parentTicks - ($parentTicks % 10))) { continue }
        $child = Get-Process -Id $entry.ProcessId -ErrorAction SilentlyContinue
        if (-not $child) { continue }
        $owned = $false
        try {
            $null = $child.Handle
            $ticks = Get-LocalProcessStartTicks $child
            $owned = $ticks -gt $parentTicks -and ($ticks - ($ticks % 10)) -eq $childTicks
        } catch {
            # The snapshot may contain a child that has already exited.
        } finally {
            if (-not $owned) { $child.Dispose() }
        }
        if (-not $owned) { continue }
        $tree.Add($child)
        Add-LocalChildProcesses $child $snapshot $tree
    }
}

function Stop-LocalService($record) {
    $process = Get-LocalProcess $record -HoldHandle
    if (-not $process) {
        $running = Get-LocalProcess $record
        if ($running) {
            $running.Dispose()
            throw "Could not acquire a process handle for $($record.name) (PID $($record.pid))."
        }
        return
    }
    $tree = [Collections.Generic.List[Diagnostics.Process]]::new()
    $tree.Add($process)
    try {
        # The Python venv launcher can have a Python child that owns the server port.
        $snapshot = @{}
        foreach ($entry in Get-CimInstance -ClassName Win32_Process -Property ProcessId,ParentProcessId,CreationDate) {
            $parentId = [int]$entry.ParentProcessId
            if (-not $snapshot.ContainsKey($parentId)) { $snapshot[$parentId] = @() }
            $snapshot[$parentId] += $entry
        }
        Add-LocalChildProcesses $process $snapshot $tree
        foreach ($member in $tree) {
            try {
                if (-not $member.HasExited) { $member.Kill() }
                if (-not $member.WaitForExit(5000)) { throw "Process did not exit (PID $($member.Id))." }
            } catch {
                if (-not $member.HasExited) { throw }
            }
        }
    } finally {
        foreach ($member in $tree) { $member.Dispose() }
    }
}

function Get-LocalState($name) {
    $path = Join-Path $runtimeDir "$name.json"
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return }
    $content = Get-Content -LiteralPath $path -Raw
    if ([string]::IsNullOrWhiteSpace($content)) { return }
    try { $record = ConvertFrom-Json -InputObject $content -ErrorAction Stop }
    catch { return }
    if ($record -is [pscustomobject] -and $record.name -eq $name) { return $record }
}

function Get-RunningLocalState($name) {
    $record = Get-LocalState $name
    $process = Get-LocalProcess $record
    if ($process) {
        $process.Dispose()
        return $record
    }
}

function Save-LocalState($record) {
    $path = Join-Path $runtimeDir "$($record.name).json"
    $temporaryPath = "$path.tmp"
    $record | ConvertTo-Json | Set-Content -LiteralPath $temporaryPath -Encoding UTF8
    if ([IO.File]::Exists($path)) { [IO.File]::Replace($temporaryPath, $path, [NullString]::Value) }
    else { [IO.File]::Move($temporaryPath, $path) }
}

function Clear-LocalState($name) {
    $path = Join-Path $runtimeDir "$name.json"
    if (Test-Path -LiteralPath $path -PathType Leaf) {
        Remove-Item -LiteralPath $path
    }
}

function Get-LocalDockerDirectories {
    if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'Programs/DockerDesktop' }
    if ($env:ProgramFiles) { Join-Path $env:ProgramFiles 'Docker/Docker' }
}

function Find-LocalDocker {
    $docker = Find-LocalExecutable @('docker.exe', 'docker')
    if ($docker) { return $docker }
    foreach ($directory in Get-LocalDockerDirectories) {
        $candidate = Join-Path $directory 'resources/bin/docker.exe'
        if (Test-Path -LiteralPath $candidate -PathType Leaf -ErrorAction SilentlyContinue) { return $candidate }
    }
}

function Test-LocalDockerEngine([string]$Docker) {
    $ErrorActionPreference = 'Continue'
    $server = & $Docker info --format '{{.ServerVersion}}' 2>$null
    return ($LASTEXITCODE -eq 0 -and [bool]$server)
}

function Wait-LocalDockerEngine([string]$Docker) {
    if (Test-LocalDockerEngine $Docker) { return }
    if (-not (Get-Process -Name 'Docker Desktop' -ErrorAction SilentlyContinue)) {
        # Include custom installation paths when the CLI was found on PATH.
        $directories = @((Split-Path (Split-Path (Split-Path $Docker)))) + @(Get-LocalDockerDirectories)
        $desktop = $directories | Where-Object { $_ } | ForEach-Object { Join-Path $_ 'Docker Desktop.exe' } |
            Where-Object { Test-Path -LiteralPath $_ -PathType Leaf -ErrorAction SilentlyContinue } |
            Select-Object -First 1
        if (-not $desktop) { throw 'Docker Desktop could not be located.' }
        Write-Host 'Starting Docker Desktop...'
        Start-Process -FilePath $desktop -WindowStyle Hidden
    }
    $deadline = [DateTime]::UtcNow.AddMinutes(2)
    do {
        Start-Sleep -Seconds 2
        if (Test-LocalDockerEngine $Docker) { return }
    } while ([DateTime]::UtcNow -lt $deadline)
    throw 'Docker Engine did not become ready. Check Docker Desktop and the active Docker context.'
}

function Get-NlcnComposeArguments([string]$Repository) {
    'compose', '--project-directory', $Repository, '-f', (Join-Path $Repository 'docker-compose.yml')
}

function Get-RunningNlcnContainers([string]$Docker, [string[]]$Compose) {
    & $Docker @Compose ps --quiet frontend backend ml-service
    if ($LASTEXITCODE -ne 0) { throw 'Could not check the NLCN Docker services.' }
}

function Start-NlcnPostgres([string]$Docker, [string[]]$Compose, [int]$PublishedPort) {
    $ids = @(& $Docker @Compose ps --all --quiet postgres)
    if ($LASTEXITCODE -ne 0 -or $ids.Count -ne 1) {
        throw 'Expected one existing PostgreSQL container for this Compose project. Verify the checkout and Docker context.'
    }
    $container = & $Docker inspect $ids[0] | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or -not $container.Id) { throw 'Could not inspect the existing PostgreSQL container.' }
    if ($PublishedPort) {
        $binding = $container.HostConfig.PortBindings.'5432/tcp' | Where-Object {
            $_.HostPort -eq $PublishedPort -and $_.HostIp -in '127.0.0.1', '0.0.0.0', ''
        }
        if (-not $binding) { throw "The existing PostgreSQL container does not publish local port $PublishedPort." }
    }
    if (-not $container.State.Running) {
        Write-Host 'Starting the existing NLCN PostgreSQL container...'
        & $Docker start $container.Id | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Could not start the existing PostgreSQL container.' }
    }
    return $container.Id
}

function Initialize-LocalDatabase([string]$Interpreter, [string]$Repository, [switch]$CheckOnly) {
    $preflight = Join-Path $Repository 'scripts/update_preflight.py'
    Push-Location (Join-Path $Repository 'backend')
    try {
        $config = & $Interpreter -X utf8 $preflight local-target
        if ($LASTEXITCODE -ne 0) { throw "Could not determine the local database target. $config" }
        $database = $config | ConvertFrom-Json
        if ($database.docker_port -and -not $CheckOnly) {
            $docker = Find-LocalDocker
            if (-not $docker) { throw 'Docker is required for the configured PostgreSQL container.' }
            Wait-LocalDockerEngine $docker
            $compose = @(Get-NlcnComposeArguments $Repository)
            if (Get-RunningNlcnContainers $docker $compose) {
                throw 'The NLCN application services are already running in Docker.'
            }
            $null = Start-NlcnPostgres $docker $compose $database.docker_port
        }

        $deadline = [DateTime]::UtcNow.AddSeconds(60)
        do {
            $detail = & $Interpreter -X utf8 $preflight local-connect --expected-target $database.target
            if ($LASTEXITCODE -eq 0) { return $database.target }
            if ($CheckOnly -or $database.backend -ne 'postgresql' -or $LASTEXITCODE -ne 2) { break }
            Start-Sleep -Seconds 2
        } while ([DateTime]::UtcNow -lt $deadline)
        throw "Database connection failed for $($database.target). $detail"
    } finally {
        Pop-Location
    }
}
