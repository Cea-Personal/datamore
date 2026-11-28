[CmdletBinding()]
param([string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Push-Location $Root
try {
    # Keep Python string literals single-quoted: Windows PowerShell 5.1's native
    # argument passing can strip embedded double quotes from a -c argument.
    & py -3.12 -c "import struct,sys; print(sys.executable); print(sys.version); print(struct.calcsize('P')*8); sys.exit(0 if sys.implementation.name=='cpython' and sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 else 1)"
    if ($LASTEXITCODE -ne 0) {
        throw 'CPython 3.12 x64 verification failed. See Python output above; run py --list-paths to inspect installed versions.'
    }
    & py -3.12 -m pip install 'uv==0.7.19'
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installer failed.' }
    & py -3.12 -m uv sync --locked --all-extras
    if ($LASTEXITCODE -ne 0) { throw 'Locked environment installation failed.' }
    $StateRoot = Join-Path $Root 'var'
    New-Item -ItemType Directory -Force $StateRoot | Out-Null
    New-Item -ItemType File -Force (Join-Path $StateRoot 'EMERGENCY_DISABLE') | Out-Null
    $EnvFile = Join-Path $Root '.env.windows'
    if (-not (Test-Path $EnvFile)) { Copy-Item '.env.example' $EnvFile }
    $Identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    & icacls $EnvFile /inheritance:r /grant:r "${Identity}:(R,W)" 'SYSTEM:(F)' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Environment ACL setup failed.' }
    & icacls $StateRoot /inheritance:r /grant:r "${Identity}:(OI)(CI)F" 'SYSTEM:(OI)(CI)F' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Data ACL setup failed.' }
    & '.\.venv\Scripts\python.exe' -m pytest -m 'not integration and not calendar_integration' -q
    if ($LASTEXITCODE -ne 0) { throw 'Offline acceptance failed. Startup remains disabled.' }
    & '.\.venv\Scripts\python.exe' -m codex_trading.execution.worker --check --env-file $EnvFile
    if ($LASTEXITCODE -ne 0) { throw 'Configuration validation failed.' }
    Write-Output 'Installed. Emergency disable is ON. Configure and review locally before startup.'
} finally { Pop-Location }
