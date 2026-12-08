[CmdletBinding()]
param([Parameter(DontShow)][IO.FileStream]$RuntimeLock)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts/local-runtime.ps1')

$ownsRuntimeLock = -not $RuntimeLock
$RuntimeLock = Lock-LocalRuntime $RuntimeLock
try {
    $failures = @()
    foreach ($name in 'frontend', 'backend', 'ml-service') {
        try {
            $record = Get-LocalState $name
            if ($record) { Stop-LocalService $record }
            Clear-LocalState $name
        } catch {
            $failures += $_.Exception.Message
        }
    }
    if ($failures.Count) { throw ($failures -join [Environment]::NewLine) }
    Write-Host 'NLCN local services stopped.'
} finally {
    if ($ownsRuntimeLock) { $RuntimeLock.Dispose() }
}
