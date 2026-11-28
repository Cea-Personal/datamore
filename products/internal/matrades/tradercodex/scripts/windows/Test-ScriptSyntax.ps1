$ErrorActionPreference = 'Stop'
$Failed = $false
Get-ChildItem -Path $PSScriptRoot -Filter '*.ps1' | ForEach-Object {
    $Tokens = $null
    $ParseErrors = $null
    [System.Management.Automation.Language.Parser]::ParseFile($_.FullName, [ref]$Tokens, [ref]$ParseErrors) | Out-Null
    if ($ParseErrors.Count -gt 0) { $Failed = $true; Write-Output $_.Name }
}
if ($Failed) { throw 'PowerShell script syntax validation failed.' }
Write-Output 'All Windows scripts parsed successfully. No deployment actions executed.'
