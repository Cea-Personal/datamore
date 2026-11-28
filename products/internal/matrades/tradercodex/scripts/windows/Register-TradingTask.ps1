[CmdletBinding()]
param(
    [string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path,
    [string]$TaskName = 'CodexTrading-Interactive',
    [switch]$Notifications
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$Identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$Python = (Resolve-Path (Join-Path $Root '.venv/Scripts/python.exe')).Path
$EnvFile = (Resolve-Path (Join-Path $Root '.env.windows')).Path
$Config = (Resolve-Path (Join-Path $Root 'config/paper-setup.windows.json')).Path
$Launcher = (Resolve-Path (Join-Path $Root 'scripts/windows/Start-PaperTrading.ps1')).Path
$ShellPath = (Get-Command powershell.exe -ErrorAction Stop).Source
foreach ($Value in @($Python, $EnvFile, $Config, $TaskName, $Launcher, $Root)) {
    if ($Value -match '["\r\n]') { throw 'Invalid task path/name.' }
}
$TradingArguments = "-NoProfile -File `"$Launcher`" -Root `"$Root`" -EnvironmentFile `"$EnvFile`""
if ($Notifications) { $TradingArguments += ' -Notifications' }
$Action = New-ScheduledTaskAction -Execute $ShellPath -Argument $TradingArguments -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $Identity
$Principal = New-ScheduledTaskPrincipal -UserId $Identity -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$Task = New-ScheduledTask -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings
Register-ScheduledTask -TaskName $TaskName -InputObject $Task -Force | Out-Null
Write-Output 'Interactive logon task registered. No password, service or automatic Windows login configured.'
