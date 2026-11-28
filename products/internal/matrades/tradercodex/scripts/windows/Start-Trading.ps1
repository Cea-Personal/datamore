[CmdletBinding()]
param(
    [string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path,
    [string]$EnvironmentFile = '.env.windows',
    [string]$WorkerConfig = 'config/worker.json',
    [switch]$Notifications
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Push-Location $Root
try {
    if (Test-Path 'var/STOP_REQUESTED') { throw 'STOP_REQUESTED is set. Review before removing it.' }
    $TradingArguments = @('-m', 'codex_trading.operations.supervisor', '--config', $WorkerConfig,
                         '--env-file', $EnvironmentFile)
    if ($Notifications) { $TradingArguments += '--notifications' }
    & '.\.venv\Scripts\python.exe' @TradingArguments
    if ($LASTEXITCODE -ne 0) { throw 'Trading supervisor stopped with an error. Review local health.' }
} finally { Pop-Location }
