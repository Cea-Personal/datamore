[CmdletBinding()]
param(
    [string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path,
    [switch]$PublicSources,
    [string]$HistoryRoot
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Push-Location $Root
$PreviousPythonPath = $env:PYTHONPATH
try {
    if (-not (Test-Path -LiteralPath '.\.venv\Scripts\python.exe')) {
        throw 'Run this script from the existing project root containing .venv.'
    }
    $env:PYTHONPATH = (Resolve-Path '.\src').Path
    $Arguments = @('-m', 'codex_trading.operations.diagnostics', '--root', $Root,
        '--output', 'var/diagnostics/paper-latest.json')
    if ($PublicSources) { $Arguments += '--allow-network' }
    if ($HistoryRoot) { $Arguments += @('--history-root', $HistoryRoot) }
    & '.\.venv\Scripts\python.exe' @Arguments
    if ($LASTEXITCODE -ne 0) { throw 'Diagnostic could not finish. No broker operation was attempted.' }
    Write-Output 'Diagnostic saved to var/diagnostics/paper-latest.json. No broker credentials are included.'
} finally {
    $env:PYTHONPATH = $PreviousPythonPath
    Pop-Location
}
