[CmdletBinding()]
param(
    [string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path,
    [string]$EnvironmentFile = '.env.windows'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Push-Location $Root
$PreviousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = (Resolve-Path '.\src').Path
    & '.\.venv\Scripts\python.exe' -m codex_trading.operations.paper_setup --root $Root --env-file $EnvironmentFile
    if ($LASTEXITCODE -ne 0) { throw 'PAPER preparation failed. Existing account settings were preserved.' }
    $Prepared = Get-Content -LiteralPath 'config/paper-setup.windows.json' -Raw | ConvertFrom-Json
    & '.\.venv\Scripts\python.exe' -m codex_trading.news --config $Prepared.news_config --calendar-config $Prepared.calendar_config --allow-network
    if ($LASTEXITCODE -ne 0) {
        Write-Warning 'PAPER configuration is prepared. Some public sources are unavailable; their coverage remains blocked. See the source results above.'
    }
    Write-Output 'Prepared with entry protection ON. Start observation with .\scripts\windows\Start-PaperTrading.ps1'
} finally {
    $env:PYTHONPATH = $PreviousPythonPath
    Pop-Location
}
