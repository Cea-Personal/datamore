[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Destination,
    [string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path,
    [int]$RetentionDays = 30
)
$ErrorActionPreference = 'Stop'
Push-Location $Root
try {
    & '.\.venv\Scripts\python.exe' -m codex_trading.operations.cli backup --state-root var --destination $Destination
    if ($LASTEXITCODE -ne 0) { throw 'Backup failed; retention not applied.' }
    & '.\.venv\Scripts\python.exe' -m codex_trading.operations.cli retain --destination $Destination --days $RetentionDays
    if ($LASTEXITCODE -ne 0) { throw 'Backup retention failed.' }
} finally { Pop-Location }
