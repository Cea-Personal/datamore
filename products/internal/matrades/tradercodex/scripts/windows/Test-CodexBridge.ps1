[CmdletBinding()]
param([string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
# Inspection only: no service installation, firewall change, credentials or MT5 calls.
$SshService = Get-Service -Name sshd -ErrorAction SilentlyContinue
$Listeners = @(Get-NetTCPConnection -LocalPort 22 -State Listen -ErrorAction SilentlyContinue)
$SnapshotConfigured = $false
$SnapshotPresent = $false
$Preparation = Join-Path $Root 'config/paper-setup.windows.json'
if (Test-Path -LiteralPath $Preparation) {
    $Setup = Get-Content -LiteralPath $Preparation -Raw | ConvertFrom-Json
    $Worker = Get-Content -LiteralPath $Setup.worker_config -Raw | ConvertFrom-Json
    if ($Worker.PSObject.Properties.Name -contains 'read_snapshot') {
        $SnapshotConfigured = [bool]$Worker.read_snapshot
        if ($SnapshotConfigured) {
            $SnapshotPath = [string]$Worker.read_snapshot
            if (-not [IO.Path]::IsPathRooted($SnapshotPath)) {
                $SnapshotPath = Join-Path $Root $SnapshotPath
            }
            $SnapshotPresent = Test-Path -LiteralPath $SnapshotPath -PathType Leaf
        }
    }
}
[ordered]@{
    kind = 'CODEX_BRIDGE_READINESS'
    observed_at_utc = [DateTime]::UtcNow.ToString('o')
    windows = (Get-CimInstance Win32_OperatingSystem).Caption
    ssh_service_installed = [bool]$SshService
    ssh_service_running = [bool]($SshService -and $SshService.Status -eq 'Running')
    ssh_port_22_listening = [bool]$Listeners.Count
    snapshot_configured = $SnapshotConfigured
    snapshot_file_present = $SnapshotPresent
    remote_access_verified = $false
    configuration_changed = $false
    broker_contacted = $false
} | ConvertTo-Json
