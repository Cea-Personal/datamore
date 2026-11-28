[CmdletBinding()]
param(
    [string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path,
    [string]$EnvironmentFile = '.env.windows',
    [ValidateRange(665, 1825)][int]$Days = 730,
    [ValidateRange(1, 10)][int]$MaxPasses = 3
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Push-Location $Root
$PreviousPythonPath = $env:PYTHONPATH
try {
    $Python = (Resolve-Path '.\.venv\Scripts\python.exe').Path
    $env:PYTHONPATH = (Resolve-Path '.\src').Path
    for ($Pass = 1; $Pass -le $MaxPasses; $Pass++) {
        Write-Output "Read-only history collection: pass $Pass of $MaxPasses. Keep MT5 open."
        $Raw = & $Python -m codex_trading.operations.research_data collect `
            --env-file $EnvironmentFile --days $Days --max-chunks 1000 --allow-mt5
        if ($LASTEXITCODE -ne 0) {
            throw 'History collection failed. Earlier committed chunks remain resumable. No broker orders were sent.'
        }
        $Result = ($Raw | Select-Object -Last 1) | ConvertFrom-Json
        $Pending = @($Result.incomplete_inputs | Where-Object { $_ -like '*:REQUEST_COVERAGE_MISSING' })
        if ($Pending.Count -eq 0) { break }
        Start-Sleep -Seconds 5
    }
    Write-Output "Archive: $($Result.archive)"
    Write-Output "SHA256: $($Result.sha256)"
    Write-Output "Remaining request intervals: $($Pending.Count)"
    Write-Output 'Copy this archive to the Mac using Remote Desktop folder sharing. Do not copy .env.windows.'
    Write-Output 'Unknown historical sessions, missing candles or unavailable past news stay explicitly unverified.'
} finally {
    $env:PYTHONPATH = $PreviousPythonPath
    Pop-Location
}
