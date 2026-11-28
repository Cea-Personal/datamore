[CmdletBinding()]
param(
    [string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path,
    [string]$EnvironmentFile = '.env.windows',
    [switch]$Notifications
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Push-Location $Root
$PreviousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = (Resolve-Path '.\src').Path
    $TradingArguments = @('-m', 'codex_trading.operations.paper_start', '--env-file', $EnvironmentFile)
    if ($Notifications) { $TradingArguments += '--notifications' }
    & '.\.venv\Scripts\python.exe' @TradingArguments
    if ($LASTEXITCODE -ne 0) { throw 'PAPER observation stopped with an error. Inspect local health and logs.' }
} finally {
    $env:PYTHONPATH = $PreviousPythonPath
    Pop-Location
}
