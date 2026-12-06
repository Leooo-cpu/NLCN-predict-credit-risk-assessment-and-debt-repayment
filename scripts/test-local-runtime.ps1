param(
    [Parameter(Mandatory)][string]$Python,
    [Parameter(Mandatory)][string]$FixtureDirectory
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'local-runtime.ps1')
$interpreter = Resolve-LocalPython $Python $repo (Get-Location).ProviderPath
$git = Find-LocalExecutable @('git.exe', 'git')
$fixture = New-Item -ItemType Directory -Path $FixtureDirectory -Force
$commands = New-Item -ItemType Directory -Path (Join-Path $fixture.FullName 'bin') -Force
Copy-Item -LiteralPath $git -Destination (Join-Path $commands.FullName 'docker.exe')
Set-Content -LiteralPath (Join-Path $commands.FullName 'docker.cmd') -Value '@exit /b 1'

$previousPath = $env:PATH
try {
    $env:PATH = "$($commands.FullName);$previousPath"
    $dockerPaths = @(Find-LocalExecutable @('docker.exe', 'docker'))
    if ($dockerPaths.Count -ne 1 -or $dockerPaths[0] -ne (Join-Path $commands.FullName 'docker.exe')) {
        throw 'Expected exactly one Docker executable, with docker.exe taking priority.'
    }
} finally {
    $env:PATH = $previousPath
}

$directory = Split-Path $interpreter -Parent
$relative = '.\' + (Split-Path $interpreter -Leaf)
if ((Resolve-LocalPython $relative $repo $directory) -ne $interpreter) { throw 'Relative Python resolution failed.' }
if ((Resolve-LocalPython $interpreter $repo $fixture.FullName) -ne $interpreter) { throw 'Absolute Python resolution failed.' }
$missingReported = $false
try { Resolve-LocalPython '.\missing\Scripts\python.exe' $repo $fixture.FullName | Out-Null }
catch { $missingReported = $_.Exception.Message.Contains((Join-Path $fixture.FullName 'missing\Scripts\python.exe')) }
if (-not $missingReported) { throw 'Missing Python diagnostic did not include the resolved path.' }
if (@(Get-LocalVenvDirectories $repo).Count -ne 3) { throw 'Missing supported virtual environment locations.' }
Write-Host 'Executable selection, relative and absolute Python paths, and missing-path diagnostics passed.'
