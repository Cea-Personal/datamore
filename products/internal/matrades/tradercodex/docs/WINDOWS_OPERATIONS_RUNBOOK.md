# Windows operations: PAPER first, explicitly approved DEMO only

This is a deployment implementation and acceptance runbook. No Hetzner infrastructure,
terminal, notification or broker execution test was run from the macOS development host.
LIVE is unavailable. Matrades stays separate and untouched.

## 1. Establish the Windows session and deployment directory

Use a dedicated, least-privilege Windows trading user and a project-owned checkout of the
reviewed revision. Install CPython 3.12 x64. Open PowerShell **in that existing checkout**;
all paths below derive from it, so no server drive, login, terminal path or repository URL
is assumed. Keep the reviewed source, `uv.lock`, tests, scripts and configuration together.

```powershell
$Root = (Get-Location).Path
Test-Path (Join-Path $Root 'pyproject.toml')
py -3.12 -c "import sys,struct; print(sys.version); print(struct.calcsize('P')*8)"
& .\scripts\windows\Initialize-Trading.ps1 -Root $Root
```

Initialization installs uv 0.7.19, then `uv sync --locked --all-extras`, runs offline tests,
protects `.env.windows` and `var` ACLs and creates `var/EMERGENCY_DISABLE`. It does not start
MT5, switch accounts, register tasks, send notifications or start the worker. Re-running
initialization intentionally re-enables the emergency file. Do not bypass execution policy
with a downloaded command; review/unblock the local scripts according to your Windows policy.

If `py` is not recognized, install/repair the Python launcher and reopen PowerShell.
If the Python preflight fails, inspect the actual interpreter before reinstalling:

```powershell
py --list-paths
py -3.12 -c "import sys,struct; print(sys.executable); print(sys.version); print(struct.calcsize('P')*8)"
```

The result must show Python 3.12.x and 64. A missing 3.12 runtime or a result of 32
requires a separate Python 3.12 x64 installation. Other Python installations can remain.
Older copies of `Initialize-Trading.ps1` embedded `struct.calcsize("P")` inside a
single-quoted PowerShell argument. Windows PowerShell 5.1 can remove those embedded
double quotes and cause `NameError: name 'P' is not defined`; use the corrected script
with Python's `'P'` literal. Do not remove the version/bitness check. These diagnostics
do not initialize MT5 or inspect credentials.

An alternative dependency installation using the actual repository lockfile is:

```powershell
py -3.12 -m pip install uv==0.7.19
py -3.12 -m uv sync --locked --all-extras
.\.venv\Scripts\python.exe -m pytest -m 'not integration' -q
```

## 2. Configure locally, without exposing secrets

Edit `.env.windows` locally; never paste its contents into Codex, logs or a report. Set the
expected existing account/server and actual terminal executable path using Stage 1 names.
The adapter attaches without `login()` and ignores PASSWORD. Reuse the verified broker
symbol overrides, bar anchors and session schedule from the
[Windows integration guide](WINDOWS_MT5_INTEGRATION_TESTING.md). Do not change MT5 account
configuration to make tests pass.

Operator-reviewed configuration is in:

- `config/worker.json`: PAPER initially; exact account/server hashes, explicit evidence
  paths and per-symbol `CurrentCosts` JSON paths, no directory discovery.
- `config/portfolio.json`: same identity/currency, verified cost per lot and conservative
  limits. Kill switch defaults on; resolve settings before first tracking initialization.
- `config/assurance.json`: same expected account/server, measured spread limits and evidence
  thresholds. Default missing bindings/spread limits block approval.
- `config/strategies.json`: exact versions plus operator authorizations. Six draft strategies
  remain inactive until evidence and forward testing justify approval.
- `config/intelligence.json`, fundamental input file and verified schedules: current sources,
  UTC provenance, economic-calendar coverage and point-in-time analysis inputs.

Keep research output outside production paths. Updates to implementation hashes invalidate
earlier validation; re-verify and review the exact deployed version. No script promotes a
strategy. Do not lower thresholds merely to produce trades.

```powershell
$EnvFile = Join-Path $Root '.env.windows'
$WorkerConfig = Join-Path $Root 'config/worker.json'
.\.venv\Scripts\python.exe -m codex_trading.execution.worker --check --config $WorkerConfig --env-file $EnvFile
.\.venv\Scripts\python.exe -m pytest tests/integration/test_mt5_windows.py -q --mt5-integration --mt5-env-file $EnvFile
```

The 16 Stage 1 tests are read-only and may inspect a live account. DEMO acceptance checks
in `tests/integration/test_demo_acceptance.py` refuse live accounts; see Stage 6 instructions.
Do not run the trading worker in DEMO on a live account. Do not enable external API trading
in an existing live terminal for this project. Use a separately operator-configured demo
terminal/session when eventually authorized.

## 3. MT5 desktop session requirements

MT5 and Python must run as the same dedicated user in the same interactive Windows session.
Start MT5 manually and confirm its existing account and broker connection. Do not run this
worker as LocalSystem or assume a Session 0 Windows service can access a desktop terminal.
The supplied task uses `Interactive` logon type and `Limited` privilege; it has no password
and runs only while that user is logged on. Microsoft documents the
[interactive task security context](https://learn.microsoft.com/en-us/windows/win32/taskschd/security-contexts-for-running-tasks).

RDP **disconnect** normally leaves the session running; **sign out/log off** terminates it.
Server session time limits, updates and security policies can still end disconnected sessions.
Inspect those policies with your server administrator; the scripts do not change them.
Lock the desktop when disconnected and restrict RDP to approved VPN/source addresses.

After Windows reboot there is no trading until the operator logs in and MT5 becomes available.
The task starts at user logon; the adapter can initialize the explicitly configured terminal,
but successful broker reconnection must be verified. Automatic login, stored Windows login
passwords and autologon registry changes are intentionally absent. Continuous recovery across
reboot without human sign-in is **not claimed**. Choose an explicitly reviewed session/startup
security policy before describing this deployment as fully unattended after reboot.

## 4. Start, supervise and stop

Keep `EMERGENCY_DISABLE` present for the first supervised observation run. It blocks new entries
but leaves predefined protective management available for known owned positions.

```powershell
& .\scripts\windows\Start-Trading.ps1 -Root $Root
```

The supervisor restarts failed workers with bounded backoff and stops after its restart
budget is exhausted. A stale worker watchdog disables entries. Per-account OS locks and
SQLite leases prevent duplicate workers, including separate checkouts for the same Windows
user. Protect against different Windows users starting execution for the same account by
granting terminal/execution credentials only to the dedicated user. This is not a distributed
multi-host leader-election system; do not deploy a second execution host for the same account.

After successful PAPER observation and operator review, remove the emergency file **locally**
only when risk policy, evidence, source freshness and ownership checks are satisfied. A persistent
risk lockout remains active even if the file is removed; it has no online unlock API.

To register startup at interactive logon, after reviewing the scripts:

```powershell
& .\scripts\windows\Register-TradingTask.ps1 -Root $Root
Get-ScheduledTask -TaskName 'CodexTrading-Interactive'
Start-ScheduledTask -TaskName 'CodexTrading-Interactive'
```

To stop gracefully, use another PowerShell window in the checkout:

```powershell
& .\scripts\windows\Stop-Trading.ps1 -Root $Root
.\.venv\Scripts\python.exe -m codex_trading.operations.cli health --state-root var
```

Confirm worker `STOPPED`, process exit and broker protective orders. A stop does not liquidate
positions. For restart, investigate the stop cause, reconcile orders/deals/positions, then
remove `var/STOP_REQUESTED` locally. Keep emergency disable set during recovery and start the
supervisor again. Avoid Task Scheduler's hard End action unless graceful shutdown fails.

## 5. Monitoring and Telegram

Health covers worker/supervisor, terminal, broker, expected account identity, each instrument's
fresh quotes, scanner, risk, execution, management, journal and analysis dependencies. Missing
or expired observations are UNKNOWN. Configuration validity is not infrastructure health.
Read `var/logs/worker.jsonl` (10 MB rotation, 10 archives), component health and SQLite audit
records locally. Never print SDK raw errors or environment content.

Telegram delivery is off by default. Store bot token/chat ID only in protected `.env.windows`.
Start with `Start-Trading.ps1 -Notifications`, or register with `-Notifications`, only when
authorized to send. Alerts contain allowlisted event names, instrument and UTC timestamp;
no login, server, credentials, position size or balance. Queued events cover startup, unexpected
stop, disconnect/data loss, candidates, assurance rejection, execution/rejection, protective
events, drawdown, lockout, suspension and critical errors. Delivery uses HTTPS, a five-second
timeout and bounded retries. Exit alerts cover broker closes discovered during reconciliation;
they do not infer a stop/target cause when broker evidence does not establish it.
Telegram outage does not weaken gates. Delivery is at-least-once;
a crash after network success but before persistence can duplicate a message. Exhausted retries
remain visible in `operations.sqlite3`. No real Telegram message was sent during development.

No public MT5 control endpoint exists. Keep inbound access limited to managed RDP/VPN or an
explicitly reviewed private read bridge. Encrypt disks/backups, restrict outbound access,
patch Windows/MT5/Python under a maintenance plan and separate monitoring/research identities
from execution credentials and writable production configuration.

## 6. Backups, recovery and rollback

If offline acceptance fails with `PermissionError: [WinError 5]` while renaming a
`.partial-*` backup directory, use the corrected `src/codex_trading/operations/backup.py`.
Earlier code used SQLite connection context managers without explicitly closing the
connections. Transactions finished but Windows file handles could remain open during
directory publication or failure cleanup. The fix explicitly closes both databases
before either operation; it does not change ACLs, add retries or skip tests.

After copying the corrected source and updated `tests/operations/` files to Windows,
rerun offline acceptance from the project root:

```powershell
.\.venv\Scripts\python.exe -m pytest -m 'not integration and not calendar_integration' -q
if ($LASTEXITCODE -ne 0) { throw 'Offline acceptance still fails. Keep startup disabled.' }
```

The regression tests check handle release before publication and after failures opening
the target, copying, checking integrity and publishing. They keep strong references to
connections so garbage collection cannot conceal the leak on other operating systems.
They use temporary local SQLite databases and do not initialize MT5. Native Windows
acceptance must still be rerun on the server; retain any remaining failed-test names
and tracebacks rather than assuming every failure has this cause.

The supervisor does not delete history or audit state. Schedule the supplied backup script
under an operator-controlled Windows task, with an approved destination outside `var`; set
that task's working directory to this checkout. Choose the real destination locally:

```powershell
$BackupRoot = Read-Host 'Existing protected backup destination outside runtime data'
& .\scripts\windows\Backup-Trading.ps1 -Root $Root -Destination $BackupRoot -RetentionDays 30
```

SQLite uses its online backup API, including committed WAL data. Parquet/history metadata
copies are hash-verified. Online databases are individually consistent, not one distributed
transaction; for a coordinated maintenance snapshot stop the worker first. Retain 30 daily
backups by default, minimum seven days; archive weekly/monthly copies off-host according to
your retention policy. Immutable market history and trading audit are not automatically purged.
Back up reviewed source, lockfile and production configuration separately; escrow secrets in
an approved secret store, not the runtime backup. The default Parquet root is `var/market`;
if changed, back up that separate data root too.

Choose an actual backup and a new restore directory locally; the restore refuses overwrite:

```powershell
$Backup = Read-Host 'Actual completed backup directory'
$RestoreRoot = Read-Host 'New recovery data directory'
.\.venv\Scripts\python.exe -m codex_trading.operations.cli verify-backup $Backup
.\.venv\Scripts\python.exe -m codex_trading.operations.cli restore $Backup --destination $RestoreRoot
```

Restore creates `EMERGENCY_DISABLE`. Stop all workers before pointing configuration at restored
state. Reconcile the actual account, unresolved orders and risk reservations. Never delete an
UNKNOWN order or risk lock merely to restart. Investigate database integrity failures offline;
preserve originals, restore verified copies and establish current broker truth. A complete broker
history since last observation is required after a long outage.

For rollback: disable entries, gracefully stop, preserve data and current artifacts, restore
the previous **reviewed** code/config/lockfile, reinstall its locked dependencies, check schema
compatibility against a backup, then restart in PAPER with emergency disable present. There are
no automatic destructive migrations. Never roll back broker truth or remove unresolved order
intents. Code rollback invalidates strategy evidence hashes and needs review before new entries.

## 7. Acceptance and incident checklist

Record UTC time, revision, account mode (no identifying credentials), expected behavior,
observed behavior and evidence for every test. The following infrastructure checks are
**NOT RUN** in development:

| Test | Required observation |
|---|---|
| Worker process crash | Supervisor restarts; intents survive; no duplicated order |
| RDP disconnect | User session persists; quotes/heartbeats remain fresh; reconnect confirms |
| Windows reboot | No work before sign-in; interactive logon task recovers after sign-in |
| MT5 restart | Missing connection blocks entries; expected identity is rechecked on recovery |
| Network interruption | Quotes become unavailable; no stale execution; recovery is bounded |
| Database restore | Integrity/hashes pass; emergency disable set; broker reconciliation required |
| Telegram failure | Outbox retries; trading protections remain independent |
| Unknown order | Broker history resolves it or entries stay blocked; never blind retry |
| Second worker | OS lock/lease rejects it; first remains authoritative |
| Broker SL/TP | Native demo acceptance observes actual protective orders, not only local records |

Offline automated tests cover lock/restart-budget behavior, stale/missing health, notification
failure, WAL backups, corrupt manifests and fail-closed restores, plus Stage 5–6 order/risk
fault simulations. These do not establish Windows service/session or real broker acceptance.

During an incident: create emergency disable; preserve protective broker orders; capture
redacted health and local state; investigate identity, connection, unknown orders and data age;
do not manually retry orders; recover from verified state; document operator resolution and
run PAPER acceptance before resuming approved DEMO entries. Financial capital controls remain
authoritative when Codex, Telegram or monitoring is unavailable.
