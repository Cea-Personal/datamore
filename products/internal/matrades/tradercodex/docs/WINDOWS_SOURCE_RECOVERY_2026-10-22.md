# Recover public sources and install the missing SSH server

The [current installation guide](WINDOWS_CURRENT_INSTALLATION.md) consolidates the
code updates. This dated guide retains source-recovery procedures; its old patch ZIP
does not need to be applied again after the consolidated current bundle.

## What the October 22 diagnostic establishes

| Observation | Conclusion |
|---|---|
| Octa, Fed, Fed rates and BEA report successful collections | Those public source connections are working. This does not establish every required news category. |
| ECB and CoinDesk TLS checks fail with verification code 20 | Certificate-chain validation failed. The report cannot distinguish a missing root, missing intermediate, interception or publisher misconfiguration. |
| BLS CPI and jobs return HTTP 403 | The publisher denied these requests. Repairing TLS does not remove that restriction. |
| Forex Factory reports `FAILURE_LIMIT`, with three failures on October 20 | Its persistent source circuit breaker is still active. The October 22 TLS probe succeeded, but no new calendar HTTP request was made. |
| Every analysis frame reports `history_completeness_not_established` | Stored candle quality remains unconfirmed. This is separate from news availability. |
| Worker and supervisor last updated around 17:02:40 UTC; report starts 17:03:14 UTC | Both were about 34 seconds old. Stopping the stack for diagnostics can explain this; the report alone does not establish a hung worker. |
| Windows cannot find `sshd` and has no port 22 listener | There is no registered SSH server service/listener. Installing only OpenSSH Client is insufficient. |

## Apply the public-source repair

This update adds `truststore==0.10.5` and passes an explicit verified SSL context to
the existing public collectors and diagnostic. On Windows it uses CryptoAPI certificate
validation, including native chain building. Other platforms retain their Python default
validator. It does not globally modify SSL, import certificates, disable validation or
alter broker settings. The library's behavior is documented by
[Truststore](https://truststore.readthedocs.io/en/latest/#user-guide).

The public wheel is included under `vendor/wheels/`, with its PyPI SHA-256 pinned in
`requirements/windows-news.txt`. Installation needs no public package download. This
updates the project environment; it does not guarantee that Windows will trust a bad or
unrecoverable publisher certificate. A failed validation remains blocked.

Place `tradercodex-source-recovery-2026-10-22.zip` directly in the existing Windows project.
Stop the existing PAPER stack and wait for its foreground process to return to the prompt:

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
.\scripts\windows\Stop-Trading.ps1
```

Then merge the patch into that same project and install the included dependency:

```powershell
Expand-Archive '.\tradercodex-source-recovery-2026-10-22.zip' -DestinationPath '.' -Force
.\.venv\Scripts\python.exe -m ensurepip --upgrade
if ($LASTEXITCODE -ne 0) { throw 'Bundled pip bootstrap failed; keep the stack stopped.' }
.\.venv\Scripts\python.exe -m pip install --no-index --find-links '.\vendor\wheels' --require-hashes -r '.\requirements\windows-news.txt'
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed; keep the stack stopped.' }
.\scripts\windows\Test-ScriptSyntax.ps1
.\.venv\Scripts\python.exe -m pytest -q -m 'not integration and not calendar_integration'
if ($LASTEXITCODE -ne 0) { throw 'Offline tests failed; keep the stack stopped.' }
```

The existing environment was created by `uv`, which can omit `pip`. CPython's
[`ensurepip`](https://docs.python.org/3.12/library/ensurepip.html) installs its bundled
installer into that same environment without internet access. It does not recreate
the environment, reinstall Python or alter trading state. If the ZIP has already been
extracted and dependency installation stopped with `No module named pip`, start at
the `ensurepip` command above; no fresh download or extraction is required.

If offline unit tests fail with `refuse to rebind an existing account configuration`,
apply the [test-isolation correction](WINDOWS_TEST_ISOLATION_FIX.md). The faulty unit
fixture copied deployed account policies before supplying a synthetic identity. Do not
edit real account hashes or weaken the production rebinding guard to make tests pass.

Keep the existing `.venv`, `.env.windows`, generated account-bound configuration, Parquet
and databases. No initialization, strategy activation, risk-policy edit or database deletion
is needed. Source-code evidence fingerprints may require independent revalidation; the patch
never renews strategy evidence or permissions.

## Recover Forex Factory once

The existing explicit operator reset clears source failure counts and preserves request
pacing. It does not clear trading risk lockouts, change any orders or manufacture calendar
coverage. After the tests pass, while the stack is stopped, run:

```powershell
$env:PYTHONPATH = (Resolve-Path '.\src').Path
$PaperSetup = Get-Content '.\config\paper-setup.windows.json' -Raw | ConvertFrom-Json
.\.venv\Scripts\python.exe -m codex_trading.calendar reset-failures --config $PaperSetup.calendar_config
if ($LASTEXITCODE -ne 0) { throw 'Calendar reset failed.' }
.\.venv\Scripts\python.exe -m codex_trading.calendar collect --config $PaperSetup.calendar_config --allow-network
```

Successful collection reports an event count and `coverage_verified: true`. That still
requires the stored coverage to span the engine's required forward window. If the result
is `COOLDOWN`, preserve the waiting period and make one later attempt. For any other failure,
stop and inspect that code. Do not repeatedly reset counts or delete the shared rate database.
Historical calendar backfill resumes through the existing separately paced collector after
restart; it is not substituted for current event coverage.

## Recheck sources and candle metadata

```powershell
.\scripts\windows\Test-PaperTrading.ps1 -PublicSources
```

Inspect `tls_backend: WINDOWS_NATIVE_CRYPTOAPI`, the ECB/CoinDesk `tls` results and
`public_collection.forex_factory`. News collection still respects its 15-minute refresh;
old generic statuses can remain until a real refresh. BLS HTTP 403 remains a separate
provider-access gap and is not bypassed by this patch.

The updated `var\diagnostics\paper-latest.json` also includes `history_quality` and
`historical_session_evidence`. For each instrument/timeframe it reports stored chunk counts,
quality issues, missing opens, policy-generation count and date range. It reads at most 500
latest manifests per catalog, identifies truncated inspections, and never changes candles,
completeness labels or Parquet files. No prices or account identifiers are exported.

The default history location is `var\market`, scoped internally to the configured account.
If the configured storage is elsewhere, pass its actual location using `-HistoryRoot`;
`catalog_present: false` in the default location does not establish that all storage is empty.
The command does not read `.env.windows` to discover a private custom path.

The supplied Octa session evidence begins October 20, 2026, while a 300-bar D1 request
extends many months earlier. Today's hours cannot establish historical holiday or DST
coverage. Cached generations can also differ in their validation policy. The metadata
distinguishes these possibilities from reported missing candles; none is silently waived.
Send this updated diagnostic JSON for review of the actual stored issues.

Restart protected observation after successful offline checks:

```powershell
Remove-Item '.\var\STOP_REQUESTED' -ErrorAction SilentlyContinue
.\scripts\windows\Start-PaperTrading.ps1
```

Leave `EMERGENCY_DISABLE`, the risk kill switch and strategy approvals intact. Run the
diagnostic in another PowerShell window while the stack is running to check advancing
worker/supervisor/scan timestamps. A stopped-stack diagnostic is not a live heartbeat test.

## Install OpenSSH Server through RDP

This is a separate Windows administration step. These commands follow
[Microsoft's OpenSSH Server instructions](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse)
for supported Windows Server versions. They do not access MT5. No server installation or
firewall change was performed by this development task.

First obtain the exact public source IP to allow for the Mac, or its established private
VPN address if using a VPN transport. Keep that address restricted in both Windows and any
Hetzner firewall. Do not enter the server's own IP as the client address. If the allowed
client address is unknown, finish the public-source recovery first and leave this step pending.

In **PowerShell as Administrator**, with the allowed client address available:

```powershell
$SshClientAddress = [System.Net.IPAddress]::Parse((Read-Host 'Allowed Mac or VPN client IP')).ToString()
$SshInstall = Add-WindowsCapability -Online -Name 'OpenSSH.Server~~~~0.0.1.0'
if ($SshInstall.RestartNeeded) { throw 'Windows requires a reboot; schedule it separately before continuing.' }
$SshRule = Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue
if ($SshRule) {
    Set-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -Enabled True -RemoteAddress $SshClientAddress
} else {
    New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'Restricted OpenSSH Server' -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 -RemoteAddress $SshClientAddress
}
Set-Service -Name sshd -StartupType Automatic
Start-Service sshd
Get-Service sshd
Get-NetTCPConnection -LocalPort 22 -State Listen
Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' | Get-NetFirewallAddressFilter
```

Expected local results: service `Running`, a port 22 listener, and only the supplied client
address on this rule. Check other firewall rules and any provider firewall for broader or
blocking rules. Windows feature-installation errors need their actual code investigated;
do not change update policies or reboot the trading server automatically.

Confirm `2.29.56.16` is the public address of this server in the Hetzner console. Reachability
is only the first step: verify host keys through RDP and provision the dedicated, restricted,
key-authenticated monitoring identity and snapshot transfer before connecting Codex. No
Administrator password or broker credential should be pasted into chat. The existing
[Stage 8 read-only bridge](STAGE_8_CODEX_INTELLIGENCE.md) remains the integration contract.

## Verified scope

Development verification: 959 offline tests passed; 21 external integration cases were
deselected; 89% total coverage; Ruff lint/format and strict mypy passed. The exact dependency
wheel was SHA-256 verified against PyPI and installed into a separate empty environment
offline with hash enforcement. Lockfile changes add only the new dependency.

Windows native certificate recovery, publisher access from Hetzner, the live worker
heartbeat, Windows feature installation, firewall behavior and the remote bridge remain
operator acceptance checks. The patch does not claim those checks passed.
