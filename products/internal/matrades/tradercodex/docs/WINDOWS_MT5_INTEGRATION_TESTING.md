# Windows MT5 integration testing — existing Hetzner terminal

Repository inspected: 2026-10-13. This guide runs the **existing 16 cases** in
`tests/integration/test_mt5_windows.py`. It introduces no adapter or test. No service
installation, MT5 account configuration change or trading action is authorized by this guide.

## 1. Understand the skip gate and live-account limitations

`tests/conftest.py::pytest_collection_modifyitems` skips every `integration` case unless
both `--mt5-integration` is present and `sys.platform == "win32"`. The previous run was on
macOS without opt-in, so all 16 skipped. GitHub Actions explicitly selects
`-m "not integration"`; those hosted jobs **deselect** these cases even on Windows.

Once enabled on Windows, `terminal` in `tests/integration/test_mt5_windows.py` requires an
existing file supplied with `--mt5-env-file`, configured expected login/server, and an
existing terminal executable. Missing configuration causes setup **errors**, not skips.
`OfficialMT5Backend` additionally requires Windows AMD64 and the installed official SDK.

**A demo account is not required by these tests.** They read DEMO, CONTEST or REAL accounts.
`CODEX_TRADING_MODE=PAPER` is the application setting to keep; it does not change the
terminal's account type. `LIVE` is rejected by `Settings`, even for this read-only run.
Do not log into a different account to satisfy the tests.

**The suite is read-only for broker orders/positions, but not unconditionally free of
terminal-state changes.** The actual boundary is:

- `src/codex_trading/mt5/backend.py::READ_OPERATIONS` permits lifecycle/read calls and
  `symbol_select`. It exposes no `order_send`, `order_check`, login, cancellation, or
  position-modification operation. The test fixture's `AuditedBackend` enforces that list.
- `MT5ReadOnlyAdapter.mapping()` calls `symbol_select(name, True)` when a chosen symbol's
  `select` flag is false. That adds it to Market Watch. This is a terminal configuration
  side effect, although it does not submit a trade. See the official
  [symbol_select documentation](https://www.mql5.com/en/docs/python_metatrader5/mt5symbolselect_py).
- `initialize(path, timeout=...)` supplies no login/password/server arguments. MetaQuotes
  documents that omitted login uses the terminal's last account and that initialization
  may launch the terminal. Identity is checked **after** initialization; that check does
  not establish a guarantee against SDK startup/account-selection side effects. See
  [initialize](https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py).
- `shutdown()` disconnects the Python connection; it is not a terminal-close or trade-close
  command. See [shutdown](https://www.mql5.com/en/docs/python_metatrader5/mt5shutdown_py).
- Pytest writes local caches; the Parquet test writes real observed data into its temporary
  directory. Native history reads can populate terminal history caches.

For your **no existing configuration changes** requirement, use only the already running,
connected terminal with the intended existing account, and only broker symbols already
selected in Market Watch. Do not add symbols, change saved credentials, switch accounts,
toggle Algo Trading, edit terminal options, close/restart MT5, or stop another application.
If these preconditions do not hold, stop before running the affected tests. The unchanged
suite has no enforceable "never select symbols" option or "never launch terminal" option.
It must not be described as a hard zero-side-effect live-account test harness.

### Which cases need caution on a live account?

| Existing test | Cases | Reads and assertions | Market Watch condition |
|---|---:|---|---|
| `test_real_health_account_and_all_exposure` | 1 | Identity, account, all mappings, positions, pending orders, seven-day orders/deals | All three chosen symbols already selected |
| `test_real_symbol_specifications_and_current_quote` | 3 | Each symbol's specification and fresh bid/ask | That case's chosen symbol already selected |
| `test_real_candles_all_timeframes` | 8 | EURUSD M1/M5/M15/M30/H1/H4/D1/W1, four periods each | Chosen EURUSD symbol already selected |
| `test_real_history_each_instrument` | 3 | Each symbol's three-day H1 history and source binding | That case's chosen symbol already selected |
| `test_real_ticks_and_resumable_parquet` | 1 | EURUSD one-minute ticks, three-day H1 sync, hashes/rows and a second sync | Chosen EURUSD symbol already selected |
| **Total** | **16** | All use the same initialization/shutdown fixture | Full suite needs all three |

No case directly places, modifies or closes a trade, and none is demo-only. **All listed
cases are unsuitable under a strict no-settings-change constraint if their required symbol
is unselected. All 16 are unsuitable if attaching could start/reselect an unverified terminal
account.** There is no separate hidden execution test to exclude. Do not claim unconditional
live-account safety merely because the marker says "read-only".

## 2. Transfer this source tree and identify the existing Windows session

Use your approved file-transfer method to copy **this working tree**, including uncommitted
and untracked implementation files, to a separate Codex Trading directory on Hetzner.
Inspection found no configured Git remote; a clone URL or Windows destination cannot be
inferred. Do not use `git archive HEAD` as a substitute for the working tree: it can omit the
current adapter and tests.

Copy `pyproject.toml`, `uv.lock`, `.python-version`, `.env.example`, `AGENTS.md`, `README.md`,
and `src/`, `tests/`, `config/`, `docs/`, `research/`. `.github/` may also be copied for CI
reference. Exclude local `.venv/`, `.git/`, `.env`/other secret files, `var/`, caches, build
artifacts and research output. Do not copy or edit Matrades files or terminal profiles.

Use an interactive PowerShell session under the Windows user that owns the existing MT5
session. Confirm in the running terminal that it is connected to the intended account.
Read the existing shortcut/process executable path; do not guess an installation directory.
Do not change its existing login, server, password, profile or trading permissions.

All commands below run from the **copied project root**. The prompt uses your actual path;
no Windows installation path has been invented:

```powershell
Set-Location -LiteralPath (Read-Host 'Full path to the copied Codex Trading project root')
$ErrorActionPreference = 'Stop'
$requiredFiles = @('pyproject.toml', 'uv.lock', '.python-version', '.env.example', 'src/codex_trading/mt5/adapter.py', 'tests/conftest.py', 'tests/integration/test_mt5_windows.py', 'config/production.toml')
foreach ($file in $requiredFiles) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing project file: $file" }
}
```

This is a source checkout plus a local virtual environment, not a service deployment. Do
not create a scheduled task, Windows service, firewall change or auto-start command. Do not
reuse a Matrades virtual environment. The official package talks to local MT5; no HTTP
MT5 server, SSH tunnel or remote terminal API is used by this repository.

## 3. Install the locked dependencies with CPython 3.12 x64

Have a separate CPython 3.12 x64 installation available through `py -3.12`. The project
requires `>=3.12,<3.13`; the MT5 extra is Windows AMD64 only. Verify the chosen interpreter:

```powershell
py -3.12 -c "import sys, platform, struct; assert sys.platform == 'win32'; assert platform.machine().upper() == 'AMD64'; assert struct.calcsize('P') == 8; print(sys.executable); print(platform.python_version(), platform.machine())"
if ($LASTEXITCODE -ne 0) { throw 'CPython 3.12 Windows x64 verification failed' }
```

The following installs the same uv version used by `.github/workflows/unit-tests.yml` in
the Windows user's Python tool location, then installs trading dependencies into this
project's `.venv`. Use the independent Python installation checked above, not Matrades'
Python environment. No activation script or execution-policy change is needed.

```powershell
py -3.12 -m pip install --user uv==0.7.19
if ($LASTEXITCODE -ne 0) { throw 'uv installation failed' }
py -3.12 -m uv sync --locked --all-extras --python 3.12
if ($LASTEXITCODE -ne 0) { throw 'Locked dependency installation failed' }
```

`--all-extras` includes `dev`, `mt5` and `research`, matching unit CI. It installs the
official `MetaTrader5==5.0.6231` on Windows AMD64. `--locked` refuses a stale/missing lock
instead of silently updating it. Do not install a different MT5 version or regenerate the
lock to force a pass. uv's [installation](https://docs.astral.sh/uv/getting-started/installation/#pypi)
and [CLI reference](https://docs.astral.sh/uv/reference/cli/#uv-sync) describe the tooling.
The `py -3.12 -m uv` form requires the preceding pip installation into that interpreter's
user site; an independently installed standalone `uv.exe` does not itself provide a Python
module. Astral documents the module invocation in
[Python environment usage](https://docs.astral.sh/uv/pip/environments/).

Check the new environment without initializing MT5:

```powershell
.\.venv\Scripts\python.exe -c "import sys, platform, MetaTrader5; assert sys.version_info[:2] == (3, 12); assert platform.machine().upper() == 'AMD64'; assert MetaTrader5.__version__ == '5.0.6231'; print('Python', platform.python_version(), 'MT5 package', MetaTrader5.__version__)"
if ($LASTEXITCODE -ne 0) { throw 'Project interpreter or MT5 dependency verification failed' }
.\.venv\Scripts\python.exe -m pytest -m "not integration" -q
if ($LASTEXITCODE -ne 0) { throw 'Offline regression tests failed; stop before native testing' }
```

The current offline baseline is 257 passing cases, with native cases deselected by this
command. Installing/importing the package above does not call `initialize()`.

## 4. Configure expected identity locally, without changing the account

Create `.env` only if absent; preserve an existing project configuration:

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
notepad.exe .env
```

Protect `.env` with your existing Windows access-control process. Enter the expected values
locally in the editor, obtained from the **already selected** terminal account/executable.
Do not put them in PowerShell history, screenshots, chat, source files or test reports.
Save the file before continuing. Do not paste real values into `.env.example`.

| Exact variable | Required? | Configuration |
|---|---|---|
| `CODEX_TRADING_MT5__LOGIN` | Yes | Exact existing account login, compared as a string |
| `CODEX_TRADING_MT5__SERVER` | Yes | Exact existing server text; case/spacing must match |
| `CODEX_TRADING_MT5__TERMINAL_PATH` | Yes | Actual absolute path to the existing MT5 executable; use dotenv single quotes around a Windows path |
| `CODEX_TRADING_MODE` | Default is PAPER | Keep `PAPER`; do not set LIVE or switch the broker account |
| `CODEX_TRADING_MT5__PASSWORD` | No | Leave blank; the adapter does not use it |
| Telegram token/chat fields | No | Leave blank; not used by these tests |

The explicit `--mt5-env-file .env` option is still required even if the three MT5 values
come from process environment variables. There is no automatic `.env` loading.
`Settings(_env_file=...)` gives existing process environment variables precedence over the
file. During opted-in integration tests, the normal unit-test environment/socket isolation
is deliberately disabled. Check **names only**, without printing values:

```powershell
Get-ChildItem Env:CODEX_TRADING_* | Select-Object -ExpandProperty Name
```

If unexpected inherited values exist, use a clean, appropriately configured PowerShell
session before proceeding. Do not dump the environment or `.env`. Unknown dotenv keys,
invalid types, LIVE mode and missing credentials/path fail closed.

Optional read-policy variables already present in `.env.example`:

| Exact `CODEX_TRADING_MT5__READ_ONLY__` suffix | Default / use |
|---|---|
| `SYMBOL_OVERRIDES` | `{}`; broker names chosen in step 5 |
| `MAX_SPREAD_BPS` | `{}`; structural spread checks only until broker-specific limits are configured |
| `QUOTE_MAX_AGE_SECONDS`, `CLOCK_TOLERANCE_SECONDS` | `5`, `1`; retain freshness/clock checks |
| `RETRY_ATTEMPTS`, `RETRY_DELAY_SECONDS`, `INITIALIZE_TIMEOUT_MS` | `3`, `0.25`, `10000` |
| `MAX_BARS_PER_REQUEST` | `10000`; sufficient for the existing test windows and 24-bar sync chunks |
| `MAX_TICK_INTERVAL_SECONDS`, `MAX_TICKS_PER_REQUEST` | `3600`, `250000`; the native tick case requests one minute |
| `SCHEDULE_FILE` | Blank; optional verified schedule JSON matching `config/mt5-sessions.example.json` schema |
| `BAR_ANCHORS` | `{}`; optional verified UTC grid anchors by timeframe |

Neither a schedule nor anchors are mandatory for these 16 tests. Without them, session
availability/completeness remains UNKNOWN or potential gaps are INCOMPLETE. This suite
does **not** require COMPLETE history or an OPEN session for a diagnostic quote. Do not
invent broker hours/anchors or change limits to make assertions pass. Existing `RISK__*`
values are not used for order execution by these tests.

## 5. Discover and configure the broker's actual symbols

For a MetaQuotes demo with the observed +3-hour raw timestamps and no BTCUSD,
follow [the timestamp correction and two-instrument procedure](WINDOWS_METAQUOTES_TIME_FIX.md).
The default remains 16 tests across all three instruments. Explicit
`--mt5-symbols EURUSD,XAUUSD` collects 14 cases and retains full account/exposure
checks; record it as two-instrument acceptance, never full BTCUSD verification.

First reconfirm the selected terminal is already active/connected and its last saved
account matches the expected identity. Run only connection health and discovery initially:

```powershell
.\.venv\Scripts\python.exe -m codex_trading --env-file .env mt5-health
if ($LASTEXITCODE -ne 0) { throw 'MT5 health/identity verification failed' }
.\.venv\Scripts\python.exe -m codex_trading --env-file .env mt5-symbols
if ($LASTEXITCODE -ne 0) { throw 'Broker symbol discovery failed' }
```

`mt5-health` should report `terminal_connected`, `broker_connected` and `identity_verified`
true and a terminal build. `mt5-symbols` calls `discover_symbols()`, which **does not call
symbol_select**. These commands still use the initialization lifecycle described in step 1.
They do not print login/server credentials. Account/server references are hashes.

Discovery uses base/profit currency metadata: EUR/USD, XAU or GOLD/USD, BTC or XBT/USD. A
name like EURUSD, GOLD or BTCUSD must not be assumed. Inspect actual candidates and confirm
the intended products in the terminal. Multiple compatible candidates require an override;
no candidate, unsupported metadata or a conflicting override is a mapping error.

For an explicit choice, generate JSON using only names you have just observed:

```powershell
$brokerSymbols = [ordered]@{
    EURUSD = (Read-Host 'Exact EURUSD broker_symbol from discovery')
    XAUUSD = (Read-Host 'Exact XAUUSD broker_symbol from discovery')
    BTCUSD = (Read-Host 'Exact BTCUSD broker_symbol from discovery')
}
$brokerSymbols | ConvertTo-Json -Compress
notepad.exe .env
```

Paste that one-line JSON as the value of
`CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES` and save. Do not paste literal placeholder
names or the synthetic `.a` test names. Overrides must be unique and still match broker
currency metadata; they cannot bypass that validation. If each market has exactly one
intended candidate, the default `{}` also works.

**Before any specification, quote or native test command**, inspect the existing Market
Watch without adding/removing anything. All three chosen symbols must already be selected
(`symbol_info(...).select == True` is the exact code condition). The current discovery JSON
does not expose that flag; already displayed chosen symbols provide a practical UI check.
If the state is uncertain or a chosen symbol is absent, stop. Do not select it or rerun
tests hoping they will configure it. The original suite has no configuration switch that
forbids its automatic selection behavior. Avoid concurrent terminal/account/Market Watch
changes while testing.

## 6. Confirm collection without connecting

```powershell
.\.venv\Scripts\python.exe -m pytest .\tests\integration\test_mt5_windows.py -m integration --collect-only -q
if ($LASTEXITCODE -ne 0) { throw 'Integration test collection failed' }
```

Expect **16 tests collected**, with the five test functions and parametrizations in the
step 1 table. Collection runs no terminal fixture. Do not run a copied/renamed second test
module or add `--noconftest`, which would bypass repository gating/options.

## 7. Run the existing 16 tests

Reconfirm step 1's conditions immediately before this command. Use the project interpreter
to avoid a different globally installed pytest. Run one process, without parallel workers.
The following creates the ignored `var/` directory and a new XML result file there:

```powershell
New-Item -ItemType Directory -Force -Path .\var | Out-Null
.\.venv\Scripts\python.exe -m pytest .\tests\integration\test_mt5_windows.py -m integration --mt5-integration --mt5-env-file .env -vv -ra --tb=short --no-showlocals --junitxml=.\var\windows-mt5-integration.xml
$mt5TestExitCode = $LASTEXITCODE
Write-Host "MT5 integration pytest exit code: $mt5TestExitCode"
```

The repository's documented equivalent through uv is
`uv run --no-sync pytest -m integration --mt5-integration --mt5-env-file .env -q`.
The explicit file path in the primary command limits the run to these 16 cases; `-vv -ra`
also displays individual outcomes/skip reasons. `--no-showlocals` avoids dumping local
variables in failures. Do not use debugger/local-variable dumps or publish the XML unreviewed.
Keep `.env`, reports and pytest temporary data private; `var/` is already Git-ignored.

## 8. Verify results and coverage honestly

Full native case coverage requires **16 passed, 0 skipped, 0 failed, 0 errors**, exit code 0,
and the expected node names. Exit code 0 alone is insufficient: pytest also returns 0
when cases skip. The XML has case-level results; inspect counts without printing account
data or failure payloads:

```powershell
[xml]$mt5Report = Get-Content -LiteralPath .\var\windows-mt5-integration.xml -Raw
$mt5Cases = @($mt5Report.SelectNodes('//testcase'))
$mt5Skipped = @($mt5Report.SelectNodes('//testcase/skipped')).Count
$mt5Failed = @($mt5Report.SelectNodes('//testcase/failure')).Count
$mt5Errors = @($mt5Report.SelectNodes('//testcase/error')).Count
[pscustomobject]@{ Cases = $mt5Cases.Count; Skipped = $mt5Skipped; Failed = $mt5Failed; Errors = $mt5Errors; PytestExitCode = $mt5TestExitCode }
if ($mt5TestExitCode -ne 0 -or $mt5Cases.Count -ne 16 -or $mt5Skipped -ne 0 -or $mt5Failed -ne 0 -or $mt5Errors -ne 0) {
    Write-Warning 'Native verification is incomplete; review the local pytest summary and skip/error reasons.'
}
```

After the run, on the same existing terminal/account, optionally compare sanitized
diagnostics with its UI. Run these only after the Market Watch preconditions hold:

```powershell
.\.venv\Scripts\python.exe -m codex_trading --env-file .env mt5-health
.\.venv\Scripts\python.exe -m codex_trading --env-file .env mt5-account
.\.venv\Scripts\python.exe -m codex_trading --env-file .env mt5-positions
.\.venv\Scripts\python.exe -m codex_trading --env-file .env mt5-orders
```

Verify the same account/server references, expected account trade mode/currency, plausible
balance/equity/margin and the expected position/order tickets. Equity, prices and floating
P&L can change while reading; these are not atomic snapshots. Confirm the existing account
selection and Market Watch remain unchanged. Do not "repair" discrepancies with a trade,
account switch or terminal setting change. Tests do not control other EAs, user actions or
broker-triggered stops, so account activity must not automatically be attributed to them.

Passing these tests has narrower meaning than production approval:

- Quote cases may skip on STALE_PRICE or MARKET_CLOSED. A diagnostic quote with UNKNOWN
  session can pass; it is not executable-session evidence.
- Eight timeframe cases and three instrument-history cases skip if no completed bars
  are returned. An SDK `NO_HISTORY` failure is an error, not that empty-result skip.
- Positions/orders/order-history/deal-history may legitimately be empty; tuple checks do
  not prove populated records were exercised. The tick assertion can also pass on an empty
  tuple. Record empty-data coverage separately and inspect existing natural data if needed;
  never open trades to create fixtures.
- The sync test checks file integrity/row counts and only asserts that the second download
  count is no greater than the first. It can retry incomplete chunks and does not assert
  zero repeat downloads, COMPLETE coverage, nonempty tick history or production resilience.
- The previous 93% figure was offline coverage; running these 16 alone does not reproduce
  that number or establish strategy profitability, execution safety or unattended readiness.

## 9. Resolve failures without changing MT5 account settings

| Result | Interpretation and next action |
|---|---|
| All 16 skipped with opt-in/Windows reason | Check interpreter/platform and exact `--mt5-integration` flag; inspect whether the right source tree was copied |
| Explicit env-file / missing path setup error | Confirm project working directory, `.env` presence and the actual existing executable path locally |
| Identity error | Expected login/server differs from the initialized account; stop and inspect locally, never switch the account to force a pass |
| Unsupported | Verify CPython 3.12 x64, Windows AMD64 and pinned SDK installation |
| Connection / timeout / authentication | Inspect the already active terminal and broker connection; no automatic login or account edits are authorized; bounded retries cannot resolve every native fault |
| Symbol mapping | Review discovery and your local override; missing/ambiguous currency metadata cannot be bypassed |
| Stale-price / market-closed skips | Rerun during a verified broker session with an active feed; do not increase freshness limits just to pass |
| Empty bars / NO_HISTORY | Inspect existing broker/terminal history availability; current account/terminal settings remain unchanged; report unavailable coverage |
| Data quality | Check Windows clock, actual broker response/grid/schedule evidence locally; retain validation and report the issue |
| Quote rejected at the future-timestamp check | Run `mt5-clock` with the same env file to compare Windows UTC with the broker tick without weakening quote gates; see [clock diagnostics](WINDOWS_MT5_CLOCK_DIAGNOSTICS.md) |
| Storage | Check local temporary-disk access/capacity and file integrity; do not overwrite broker state or silently discard failed evidence |

Native calls are synchronous; the initialize timeout and retry count are not a hard timeout
for a hung native history call. If stalled, interrupt the test process; do not kill/restart
the existing terminal or Matrades. Review the outcome before another run. Do not weaken
tests, disable identity checks, install alternate adapters or place trades to obtain a pass.

## 10. Record completion and stop at Stage 1

Keep a private record of date/time in UTC, Windows/Python/MT5 package and terminal build,
source version/file evidence, the 16 outcomes and skips, configured mapping choices,
calendar/completeness limitations and any setup errors. Include no login, server credentials,
passwords, `.env` contents or raw account dumps in shared reports. Actual broker verification
remains unperformed until these commands are run on Hetzner and their results reviewed.

For this documentation task, the only added file is
`docs/WINDOWS_MT5_INTEGRATION_TESTING.md`. Existing adapter/tests/configuration are unchanged.
Local inspection confirmed 16 collected cases; offline regression results are reported with
the validation record below. Mock tests remain distinct from actual Windows integration. No broker
connection, Windows deployment, order action or Matrades change was performed while writing
this guide. Confirm live-account conditions and address incomplete native coverage before
requesting any separately defined Stage 2 work.

### Local validation record

Performed on macOS arm64, CPython 3.12.7, on 2026-10-13:

- `pytest --collect-only -q -m integration tests/integration/test_mt5_windows.py`:
  **16 existing cases collected**, no fixture/native connection executed.
- `pytest -q`: **257 passed, 16 skipped** with the expected Windows/opt-in reason.
- Verified the custom pytest options against `tests/conftest.py` and pytest help, the
  locked dependency/version declarations, and uv 0.7.19 sync flags against the local CLI.
- Checked repository filenames, Markdown fence balance and all 12 PowerShell command
  blocks for forbidden trade/login calls; `git diff --check` passed.
- No PowerShell interpreter or Windows terminal was available locally. These are command
  and source inspections, not a claim that PowerShell/native tests passed on Hetzner.
