# Diagnose PAPER sources and prepare the Codex connection

This is a historical diagnostic guide. Use
[the current installation guide](WINDOWS_CURRENT_INSTALLATION.md) and its single
consolidated code bundle for updates; do not replay the incremental ZIP steps below.

For the October 22 report showing certificate errors and Forex Factory's failure limit,
use the [focused source recovery update](WINDOWS_SOURCE_RECOVERY_2026-10-22.md).

This update uses the existing adapter, public collectors and private read bridge.
It does not change account settings, strategy approval, risk limits or execution mode.
No broker orders are enabled. The diagnostic commands never connect to MT5.

## What the supplied logs establish

- Terminal/account/broker observations advanced while worker/scanner/journal observations
  stayed several minutes old. The earlier worker updated those heartbeats only at the
  end of a scan, or omitted them when unknown orders suspended scanning. This can conceal
  progress; it does not prove the process was healthy or establish the cause of a stall.
- Multiple source failures were collapsed into `SOURCE_UNAVAILABLE`. That value cannot
  distinguish certificate verification, DNS, timeout, HTTP, or parsing failures.
- BLS returned HTTP 403. Calendar coverage and other sources remained unavailable.
  A calendar failure does not establish that there are no economic events.
- `risk: NEW_ENTRIES_DISABLED` is expected for protected observation. Leave the emergency
  file, kill switch and persistent risk lockouts intact.

The update records real scan checkpoints and runs existing protective management between
timeframes. During a scan, worker/scanner health is DEGRADED with a current phase. A blocked
broker request still ages out; watchdog deadlines and quote freshness are unchanged.
Unknown orders keep scanning blocked and now report that condition with current timestamps.

## 1. Install the diagnostic patch into the existing project

Download `tradercodex-paper-diagnostics-2026-10-20.zip` and put it directly in
`C:\Users\Administrator\desktop\tradercodex`. Do not run from a second extracted project.
Use PowerShell in the same Windows user session as the existing PAPER stack:

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
.\scripts\windows\Stop-Trading.ps1
```

Wait for the foreground PAPER stack to return to its prompt before replacing files. Then:

```powershell
Expand-Archive -LiteralPath '.\tradercodex-paper-diagnostics-2026-10-20.zip' -DestinationPath '.' -Force
Test-Path '.\.venv\Scripts\python.exe'
.\scripts\windows\Test-ScriptSyntax.ps1
.\.venv\Scripts\python.exe -m pytest -q -m 'not integration and not calendar_integration'
```

The Python path check must return `True`; tests must pass. The patch needs no new packages
and does not replace `.env.windows`, generated account-bound configuration, policies,
credentials or databases. Do not rerun initialization or clear source counters to apply it.

## 2. Collect the diagnostic

```powershell
.\scripts\windows\Test-PaperTrading.ps1 -PublicSources
```

The report is printed and saved at `var\diagnostics\paper-latest.json`. It contains fixed
error codes, source/health timestamps, scan phase and analysis gaps. It excludes account
identifiers, positions, environment values, secrets and raw exception text. Share this
diagnostic JSON, not `.env.windows` or a database.

Without `-PublicSources`, the command only reads local state. With it, it also tests verified
TLS to configured public publisher hosts and runs existing public collectors when due.
Public observations may be saved; trading configuration and broker state are untouched.
Collection preserves cooldowns, locks, immutable receipts and the Forex Factory failure
limit. The background collector may be busy; retry after it finishes rather than resetting
its state. TLS probes do not download calendar data or bypass a collection failure limit.

`news`, `calendar` and `worker_health` describe stored state at report start.
`tls` and `public_collection` describe the explicit checks performed afterward. Old generic
errors may remain until the normal source refresh is due. A zero command exit code means
the diagnostic completed, not that all sources are healthy.

| Result | Meaning and next action |
|---|---|
| `TLS_CERTIFICATE_VERIFY_FAILED` | Windows/Python could not validate the publisher certificate. Investigate Windows trusted roots or approved network interception; keep TLS verification enabled. |
| `DNS_LOOKUP_FAILED` | Check server DNS resolution and outbound network policy. |
| `NETWORK_TIMEOUT` / `NETWORK_CONNECTION_FAILED` | Check outbound HTTPS and provider availability. |
| `HTTP_403` / `HTTP_429` | Provider denied or limited the request. Preserve the gap and pacing; do not bypass access controls. |
| `REDIRECT_DENIED` | A reviewed publisher endpoint changed location; inspect the public redirect before changing the allowlist. |
| `DATA_FORMAT_INVALID` / `NO_NEWS_ITEMS` | The received response could not establish timestamped publications. Review its format in a controlled source test. |
| `FAILURE_LIMIT` / `COOLDOWN` | Forex Factory did not make a new request. Inspect the latest `calendar` reason; repair the cause before an operator reviews recovery. |
| `HISTORY_REQUEST` with aging timestamps | A broker/history operation has not returned. This patch does not declare that operation healthy. |
| `BROKER_QUOTE_DATA_QUALITY` | A broker quote failed existing quality checks; it remains unavailable for execution. |
| `BLOCKED_UNKNOWN_ORDER` | Keep entries suspended and investigate reconciliation. Never resubmit an unknown order blindly. |

## 3. Restart protected observation

After successful offline tests, remove only the intentional stop request:

```powershell
Remove-Item '.\var\STOP_REQUESTED' -ErrorAction SilentlyContinue
.\scripts\windows\Start-PaperTrading.ps1
```

In another PowerShell window, run `Test-PaperTrading.ps1` again. Inspect advancing scan
checkpoints and the specific analysis gaps. Some missing-data and unapproved-strategy
blocks will correctly persist. Do not remove `EMERGENCY_DISABLE` or change risk policies
to make readiness green.

## 4. Prepare the Mac-to-Windows read connection

The operator supplied `2.29.56.16`. A single TCP/22 connection attempt from the development
Mac did not establish a connection. This does not identify whether OpenSSH is missing,
stopped, filtered or listening elsewhere. RDP access alone does not connect the private MCP.
No SSH service, firewall, key, transfer or Codex MCP registration has been changed.

Run this read-only inspection through the existing RDP session:

```powershell
.\scripts\windows\Test-CodexBridge.ps1
```

Share its small JSON result with the source diagnostic. It checks the Windows version,
OpenSSH service/listener and whether the existing worker has a snapshot output configured.
It neither reads credentials nor enables publishing or access. A snapshot file's presence
does not establish that its data is current or authenticated.

The intended connection remains the Stage 8 design: the Windows worker publishes a signed,
sanitized snapshot, a separately restricted transfer identity can read only that outbox,
and the Mac runs the existing stdio MCP against its local mirror. Use a dedicated monitoring
identity; do not give Codex an Administrator shell or production database access. Verify
SSH host keys through RDP, use key authentication, restrict inbound access, and validate
SFTP permissions before transfer activation. These are deployment actions, not performed
by these diagnostic scripts. Windows OpenSSH supports a restricted SFTP session using
`ForceCommand internal-sftp`; its configuration and key locations are documented by
[Microsoft](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh-server-configuration).

Local Codex can launch the existing bridge through stdio; actual executable/configuration
paths are produced by `codex_trading.ai.credentials --mcp-example`. Its secrets must be
provisioned privately, not pasted into chat or command arguments. See the
[Stage 8 bridge contract](STAGE_8_CODEX_INTELLIGENCE.md) and
[official Codex MCP configuration](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).
The bridge is not connected until authenticated transfer, freshness and tool permission
checks succeed. Scheduled cloud work cannot be assumed to reach this private connection.

## Verification status

Development verification: **953 offline tests passed, 21 external integration tests
deselected; 89% overall coverage; Ruff lint/format passed; strict mypy passed for 106
source files.** Tests use mocked broker/network failures and synthetic scan clocks.
The Windows scripts, Windows source checks, RDP behavior and remote bridge connection have
not been executed on the Hetzner server by this development task. Use the steps above to
collect that evidence before claiming recovery or activating monitoring.

Existing strategy evidence fingerprints include source code. If separately approved
evidence exists, this source update can invalidate its fingerprint; it must remain blocked
until reviewed and revalidated. The patch does not renew evidence or authorize strategies.
