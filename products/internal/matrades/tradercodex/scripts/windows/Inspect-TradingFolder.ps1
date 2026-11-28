[CmdletBinding()]
param([string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$Root = (Resolve-Path -LiteralPath $Root).Path
# Report names and explicitly selected paths only. Never read environment values,
# account identities, database contents, credentials or process command lines.
# Nothing is moved, deleted, installed or started.
$Keep = @{
    '.venv' = 'KEEP_PYTHON_ENVIRONMENT'
    '.env.windows' = 'KEEP_PRIVATE_ENVIRONMENT'
    '.env' = 'KEEP_PRIVATE_ENVIRONMENT'
    'config' = 'KEEP_ALL_ACCOUNT_AND_RISK_CONFIGURATION'
    'var' = 'KEEP_ALL_STATE_HISTORY_LOGS_BACKUPS_AND_LOCKS'
    'src' = 'KEEP_CURRENT_CODE'
    'tests' = 'KEEP_CURRENT_TEST_SUITE'
    'scripts' = 'KEEP_CURRENT_SCRIPTS'
    'requirements' = 'KEEP_DEPENDENCY_SPECIFICATIONS'
    'vendor' = 'KEEP_OFFLINE_DEPENDENCIES'
    'docs' = 'KEEP_DOCUMENTATION'
    'workflows' = 'KEEP_RESEARCH_WORKFLOWS'
    'research' = 'KEEP_RESEARCH_AND_EVIDENCE'
    'exports' = 'KEEP_REFERENCE_MATERIAL'
    '.agents' = 'KEEP_SKILLS'
    '.codex' = 'KEEP_LOCAL_CODEX_CONFIGURATION'
    '.github' = 'KEEP_CI_CONFIGURATION'
    '.git' = 'KEEP_VERSION_CONTROL'
    '.gitignore' = 'KEEP_VERSION_CONTROL'
    '.env.example' = 'KEEP_ENVIRONMENT_TEMPLATE'
    'pyproject.toml' = 'KEEP_PROJECT_DEFINITION'
    'uv.lock' = 'KEEP_LOCKED_DEPENDENCIES'
    'AGENTS.md' = 'KEEP_PROJECT_INSTRUCTIONS'
    'README.md' = 'KEEP_PROJECT_INSTRUCTIONS'
    'CODEX_TRADING_CURRENT_RELEASE.json' = 'KEEP_CURRENT_RELEASE_RECEIPT'
}
$ReleaseName = '^tradercodex-(paper-news|paper-diagnostics|source-recovery|test-isolation|current-windows)-\d{4}-\d{2}-\d{2}$'
$EarlierReleaseName = '^codex-(metaquotes-time-fix|mt5-clock-diagnostics|mt5-quote-precision-fix|mt5-setup-inspector|mt5-spot-gold-fix|mt5-symbol-discovery-fix|mt5-usd-contracts-fix|windows-backup-fix)$'
$Receipts = @('PAPER_DIAGNOSTIC_PATCH_MANIFEST.json', 'SOURCE_RECOVERY_MANIFEST.json', 'TEST_ISOLATION_MANIFEST.json')
$Items = @(Get-ChildItem -LiteralPath $Root -Force | Sort-Object Name | ForEach-Object {
    $Classification = 'REVIEW_KEEP_UNTIL_IDENTIFIED'
    if ($Keep.ContainsKey($_.Name)) {
        $Classification = $Keep[$_.Name]
    } elseif (-not $_.PSIsContainer -and $_.Extension -eq '.zip' -and ($_.BaseName -match $ReleaseName -or $_.BaseName -match $EarlierReleaseName)) {
        $Classification = 'INSTALLER_ARCHIVE_NOT_CURRENT_CODE'
    } elseif ($_.PSIsContainer -and ($_.Name -match $ReleaseName -or $_.Name -match $EarlierReleaseName)) {
        $Classification = 'REVIEW_NESTED_COPY_CHECK_ACTIVE_REFERENCES_FIRST'
    } elseif ($Receipts -contains $_.Name) {
        $Classification = 'OLD_RELEASE_RECEIPT_KEEP_WITH_ARCHIVE'
    } elseif (@('.pytest_cache', '.mypy_cache', '.ruff_cache', '__pycache__', 'htmlcov', '.coverage') -contains $_.Name) {
        $Classification = 'OPTIONAL_GENERATED_CACHE'
    } elseif ($_.Name -like '.env*') {
        $Classification = 'KEEP_PRIVATE_ENVIRONMENT'
    }
    [ordered]@{
        name = $_.Name
        type = $(if ($_.PSIsContainer) { 'DIRECTORY' } else { 'FILE' })
        classification = $Classification
    }
})
$PreparedPaths = [ordered]@{}
$PointerStatus = 'MISSING'
$Pointer = Join-Path $Root 'config/paper-setup.windows.json'
if (Test-Path -LiteralPath $Pointer -PathType Leaf) {
    try {
        $Prepared = Get-Content -LiteralPath $Pointer -Raw | ConvertFrom-Json
        foreach ($Field in @('worker_config', 'news_config', 'calendar_config')) {
            if ($Prepared.PSObject.Properties.Name -contains $Field) {
                $PreparedPaths[$Field] = [string]$Prepared.$Field
            }
        }
        $PointerStatus = 'READ'
    } catch {
        $PointerStatus = 'UNREADABLE'
    }
}
[ordered]@{
    kind = 'TRADING_FOLDER_INVENTORY'
    root = $Root
    items = $Items
    prepared_pointer_status = $PointerStatus
    prepared_configuration_paths = $PreparedPaths
    running_processes_inspected = $false
    deletion_or_move_authorized = $false
    files_changed = $false
    broker_contacted = $false
} | ConvertTo-Json -Depth 5
