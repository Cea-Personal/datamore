[CmdletBinding()]
param(
    [string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path,
    [string]$ConfigFile = 'config/forex-factory.windows.json',
    [switch]$AllowNetwork
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if (-not $AllowNetwork) { throw 'Explicit -AllowNetwork is required for public calendar collection.' }
Push-Location $Root
try {
    & '.\.venv\Scripts\python.exe' -m codex_trading.calendar check --config $ConfigFile
    if ($LASTEXITCODE -ne 0) { throw 'Calendar configuration validation failed.' }
    & '.\.venv\Scripts\python.exe' -u -m codex_trading.calendar run --config $ConfigFile --allow-network
    if ($LASTEXITCODE -ne 0) { throw 'Calendar collection stopped. Inspect source health before retrying.' }
} finally { Pop-Location }
