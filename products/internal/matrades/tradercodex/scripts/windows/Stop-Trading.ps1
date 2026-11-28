[CmdletBinding()]
param([string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path)
$ErrorActionPreference = 'Stop'
$StateRoot = Join-Path $Root 'var'
New-Item -ItemType Directory -Force $StateRoot | Out-Null
New-Item -ItemType File -Force (Join-Path $StateRoot 'EMERGENCY_DISABLE') | Out-Null
New-Item -ItemType File -Force (Join-Path $StateRoot 'STOP_REQUESTED') | Out-Null
Write-Output 'New entries disabled; graceful stop requested. Verify STOPPED health before maintenance.'
