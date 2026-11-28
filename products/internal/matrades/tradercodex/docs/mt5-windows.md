# Windows read-only MT5 setup and verification

This stage reads market/account data through the official MetaTrader5 Python package.
It installs no service and sends no orders. The implementation has been tested locally
with synthetic MT5 responses; the native Windows terminal must be verified separately
on Hetzner. Do not change, start, stop or reuse Matrades configuration or services.

## Prepare the local Windows environment

1. Use Windows x86-64 and CPython 3.12 x64 on the same host as the terminal. The pinned
   dependency is `MetaTrader5==5.0.6231`; macOS/Linux cannot run its native integration.
2. Put this repository in its own directory with its own virtual environment. Work from
   that directory. Run diagnostics under the Windows user/session that owns the chosen
   terminal. Prefer a dedicated Codex Trading terminal instance/account; if the existing
   instance belongs to Matrades, provision an independent instance before verification.
3. Open the selected MT5 terminal manually and connect the intended account. Prefer a
   broker investor/read-only account password where supported. Configure that in the
   terminal, outside source/chat/logs. Do not enable Algo Trading for these diagnostics.
4. Check Windows time synchronization. Review the terminal's **Max bars in chart** setting
   for the historical range you need. The adapter cannot manufacture unavailable history.
5. Protect the local `.env`, terminal profile and `var/` directory with Windows ACLs for
   the operator identity. They are not intended for shared folders or source control.

PowerShell from the project root:

```powershell
py -3.12 -c "import platform, struct; print(platform.python_version(), struct.calcsize('P') * 8)"
uv sync --locked --all-extras
Copy-Item .env.example .env
notepad .env
```

In `.env`, keep `CODEX_TRADING_MODE=PAPER`. Set `CODEX_TRADING_MT5__LOGIN` to the expected
login, `CODEX_TRADING_MT5__SERVER` to the exact expected server, and
`CODEX_TRADING_MT5__TERMINAL_PATH` to the absolute selected `terminal64.exe` path. These
values must stay local. Quote Windows paths in dotenv using single quotes if needed.
Leave PASSWORD blank: it is deliberately unused. The adapter calls initialize with path
and timeout only, then verifies the already selected account; it never calls login or
switches accounts. The SDK may start the specified terminal if it is not running.

`check-config` and `status` are offline and never import/initialize the native SDK:

```powershell
uv run --no-sync codex-trading --env-file .env check-config
uv run --no-sync codex-trading --env-file .env status
uv run --no-sync pytest -m "not integration"
```

`status` describes this command's configuration, not a persistent terminal connection.
It reports trading disabled. Reading an account whose actual trade mode is REAL does not
enable LIVE mode or any execution path.

## Verify terminal, broker identity and symbols

These commands explicitly connect, read, and disconnect the Python IPC session. Shutdown
does not terminate the MT5 terminal. No credentials are command-line arguments.

```powershell
uv run --no-sync codex-trading --env-file .env mt5-health
uv run --no-sync codex-trading --env-file .env mt5-account
uv run --no-sync codex-trading --env-file .env mt5-symbols
uv run --no-sync codex-trading --env-file .env mt5-spec --symbol EURUSD
uv run --no-sync codex-trading --env-file .env mt5-spec --symbol XAUUSD
uv run --no-sync codex-trading --env-file .env mt5-spec --symbol BTCUSD
uv run --no-sync codex-trading --env-file .env mt5-positions
uv run --no-sync codex-trading --env-file .env mt5-orders
```

Health reports terminal transport, broker connection, expected identity and terminal build.
Account output contains broker name, hashed account/server references, observed trade mode,
balance/equity/free and used margin/margin level/leverage/currency/permission flags.
Exact login/server are available only as excluded SecretStr fields to local library callers;
diagnostic JSON never prints them. Hash references are pseudonyms, not encryption.

Symbol discovery compares broker base/profit currency metadata rather than guessing
suffixes or exact names. XAU/GOLD and BTC/XBT base aliases are supported. Review the actual
contract, path/product in the terminal and chosen symbols manually. A unique currency pair
does not establish that a broker product is appropriate for a strategy. If there are
multiple eligible symbols, mapping fails closed until an explicit operator choice exists.

`MT5__READ_ONLY__SYMBOL_OVERRIDES` is a JSON map of canonical names to discovered broker
names. Overrides are revalidated against broker metadata. Do not use the synthetic names
from unit tests. Selection may add a symbol to Market Watch; this is the adapter's only
terminal setting change. It does not change orders, positions or account selection.

Specification output includes contract size, point/digits, tick size and tick value
(profit/loss), min/max/step volumes, stop and freeze distances in **points**, broker spread
in **points**, floating-spread flag, trade mode, supported order types and raw order,
filling and expiration flags. Tick values can be reported as zero: this never proves that
risk is zero, and no sizing/execution engine uses them in this stage.

All open positions and pending orders are retained, including other instruments. Their
canonical symbol is null unless this adapter instance has verified that mapping. CLI
position/order reads preserve the raw broker symbol and account reference regardless.

## Current quotes and available tick history

```powershell
uv run --no-sync codex-trading --env-file .env mt5-quote --symbol EURUSD
uv run --no-sync codex-trading --env-file .env mt5-quote --symbol XAUUSD
uv run --no-sync codex-trading --env-file .env mt5-quote --symbol BTCUSD
$tickEnd = (Get-Date).ToUniversalTime()
$tickEnd = $tickEnd.AddTicks(-($tickEnd.Ticks % [TimeSpan]::TicksPerSecond))
$tickStart = $tickEnd.AddMinutes(-1).ToString('o')
$tickStop = $tickEnd.ToString('o')
uv run --no-sync codex-trading --env-file .env mt5-ticks --symbol EURUSD --start $tickStart --end $tickStop
```

A quote always makes a new SDK tick request. It rejects invalid/nonfinite/crossed prices,
invalid broker spread, excessive configured spread, stale tick time, inconsistent second
and millisecond timestamps, future clock skew and known market closure. The default age
bound is five seconds, clock tolerance one second; these are operational bounds, not
calibrated trading policy. An empty adapter spread map provides only structural spread
checks; establish instrument limits before strategy use. Portfolio risk policy remains
separate and requires its own limits.

Diagnostic quotes report session OPEN/CLOSED/UNKNOWN. Unknown session does not prove
that an order could execute. The foundation `quote()` port returns None on unknown/closed
session or any failed freshness check. Historical Parquet is never used as a current quote
cache. Historical ticks can have zero last/bid/ask fields in the broker feed; their schema
preserves those fields without treating them as current executable quotes.

Tick windows must use whole-second, aware timestamps, end at or before the current time,
and fit `MAX_TICK_INTERVAL_SECONDS` (default 3600, maximum 86400). Returned row count is
bounded by `MAX_TICKS_PER_REQUEST` (default 250000). Requests use the SDK's COPY_TICKS_ALL
constant. Identical tick timestamps are legitimate and are not silently deduplicated.
An empty successful response means no ticks were returned; it is not proof of tick coverage.
The native SDK allocates its response before the adapter can check row count; use short
windows for very active instruments.

## Trading sessions and candle grids

The [official Python API list](https://www.mql5.com/en/docs/python_metatrader5) has no
trading-session enumeration method. `SymbolInfoSessionTrade` exists in the
[MQL5 API](https://www.mql5.com/en/docs/marketinformation/symbolinfosessiontrade), not the
official Python binding. Neither a recent tick nor the symbol's trade-mode flag establishes
its session calendar. The adapter therefore reports UNKNOWN unless an operator supplies
broker-verified session evidence. Disabled trading mode independently reports CLOSED.

Copy `config/mt5-sessions.example.json` to a protected local file. It intentionally has
**no invented schedules**. Set `MT5__READ_ONLY__SCHEDULE_FILE` to its path only after filling
verified entries. The schema is `ScheduleFile` in `mt5/sessions.py`. Each canonical symbol
entry requires:

| Field | Meaning |
|---|---|
| `broker_symbol`, `server_ref` | Exact discovered symbol and server hash from diagnostics |
| `timezone` | Verified IANA timezone, e.g. broker's documented session zone; never guessed |
| `reference` | Non-secret source/version identifying the verified schedule |
| `valid_from`, `valid_until` | Aware validity interval; expired/outside returns UNKNOWN |
| `windows` | Weekly windows: weekday Monday=0, start_second inclusive, end_second exclusive |
| `overrides` | ISO local date to replacement windows; empty array means that date is closed |

Split overnight sessions at local midnight; end_second may be 86400. Override windows
must use that date's weekday. Include holidays, maintenance and broker-specific BTC weekend
rules. Verify daylight-saving transitions and refresh schedules before validity expires.
Incorrect symbol/server binding is an error, never silently ignored. No holiday/calendar
provider or calendar exporter is installed by this stage.

`MT5__READ_ONLY__BAR_ANCHORS` maps each verified timeframe to an actual broker candle-open
timestamp with UTC offset. This establishes the fixed UTC grid for gap/alignment checks.
Do not assume H4/D1/W1 alignment or infer broker timezone from a suffix. The schema supports
M1/M5/M15/M30/H1/H4/D1/W1. When broker UTC grids change seasonally, synchronize separately
validated periods with appropriate anchors; a mismatched fixed grid is rejected. Automatic
seasonal grid inference is outside this stage. Missing anchors/calendar produce explicit
UNKNOWN completeness or INCOMPLETE potential gaps, never fabricated COMPLETE history.

## Historical candles and resume

Example uses dates only to demonstrate syntax; choose an actual broker-available past
interval. All internal windows are **[start, end)**, aware and normalized to UTC. End must
not be in the future. Forming or end-truncated candles are excluded and the chunk is marked
INCOMPLETE. OHLC geometry, finite values, volumes, duplicates/order, boundaries and grid
alignment are validated. Known closed sessions are excluded from expected candle gaps.

```powershell
uv run --no-sync codex-trading --env-file .env mt5-sync --symbol EURUSD --timeframe M1 --start 2026-10-01T00:00:00Z --end 2026-10-02T00:00:00Z --chunk-bars 1000
uv run --no-sync codex-trading --env-file .env mt5-sync --symbol XAUUSD --timeframe H1 --start 2026-10-01T00:00:00Z --end 2026-10-02T00:00:00Z
uv run --no-sync codex-trading --env-file .env mt5-sync --symbol BTCUSD --timeframe H4 --start 2026-10-01T00:00:00Z --end 2026-10-02T00:00:00Z
```

Rerun the identical command after interruption: committed chunks are not downloaded again.
Extending `--end` downloads uncovered intervals. Chunk size must not exceed the configured
max bars per request (default 10000); the CLI default is 1000. Incomplete chunks are retried;
UNKNOWN chunks without detected gaps/forming bars are retained as UNKNOWN and skipped on
resume. A changed policy/calendar digest triggers revalidation downloads. An unverified
calendar can produce weekend potential gaps and repeated retries; provide verified evidence
instead of disabling checks. Max-bars/available-history limits remain broker-side limits.

Storage defaults to:

```text
var/market/mt5/<account_ref>/<canonical_symbol>/<timeframe>/
  catalog.sqlite3       # committed metadata/checkpoints, WAL during writes
  <generation>.parquet  # immutable normalized candles with byte hash in catalog
```

Each manifest records broker, account/server references, actual broker symbol, timeframe,
requested data interval, first/last candle, UTC collection time, row count, COMPLETE /
INCOMPLETE / UNKNOWN, missing opens, excluded forming bars, issues, policy hash, canonical
received-row hash and Parquet byte hash. Decimal prices are strings in Parquet; real volume
is nullable integer. Zero real volume is retained; null means absent. This preserves the
broker report without asserting economically meaningful real volume.

Parquet writes finish and fsync before the SQLite checkpoint commits. Crashes may leave
unreferenced files; they do not count as coverage. Reads verify content hashes, row count,
ordering and intervals before trusting checkpoints. Corrupt/missing files fail with STORAGE;
they are not silently skipped or overwritten as if verified. Old generations are retained
for audit and can consume disk; retention/compaction is an operator task. Use one writer
per account/symbol/timeframe. Back up the catalog with SQLite's online backup API, along
with all referenced Parquet files and validated schedule/config/code evidence. No automatic
backup, encryption or deletion is configured. Storage must never serve executable quotes.

Library access is explicit and injectable:

```python
from datetime import UTC, datetime, timedelta
from codex_trading.config import Settings
from codex_trading.models import Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.schemas import Timeframe

settings = Settings(_env_file=".env")
with MT5ReadOnlyAdapter(settings.mt5) as mt5:
    end = datetime.now(UTC)
    bars = mt5.history(Symbol.EURUSD, Timeframe.H1, end - timedelta(days=2), end)
    equity = mt5.account().equity
    positions = mt5.positions()
```

For stored chunks use `HistoryStore.manifests(...)` and `HistoryStore.read(manifest)`.
Generation/chunk intervals may overlap after policy changes or changed chunk sizes; use
manifest identity, policy and collection time when selecting research datasets. Do not
blindly concatenate every Parquet generation. No research dataset is promoted automatically.

## Historical orders/deals

```powershell
uv run --no-sync codex-trading --env-file .env mt5-history-orders --start 2026-10-01T00:00:00Z --end 2026-10-02T00:00:00Z
uv run --no-sync codex-trading --env-file .env mt5-history-deals --start 2026-10-01T00:00:00Z --end 2026-10-02T00:00:00Z
```

Order/deal schemas preserve broker type/state/entry integer codes, tickets, instrument,
volumes/prices, stops, position IDs, magic and UTC times. Deal profit, commission, swap and
fees are separate signed amounts. Balance/credit deals may have empty symbols and zero
volume/price; they are not dropped. Account and row snapshots carry collection timestamps
and source identity. Reads across separate methods are not an atomic broker snapshot;
portfolio reconciliation/risk calculations remain later work.

## Reliability and opt-in Windows tests

Retry attempts default to 3 (maximum 5), delay 0.25 seconds (maximum 2), initialize timeout
10000 ms (maximum 60000). Only connection/IPC/timeouts retry and recheck identity. Each
read is verified before and after. `MT5Error.kind` classifies connection, timeout,
authentication, identity, configuration, unsupported, no-history, request, data-quality,
stale-price, market-closed, mapping and storage failures. The SDK is synchronous: the
initialize timeout and bounded attempts do not guarantee a wall-clock timeout for a hung
native history call. A future supervisor must address native process hangs before unattended
operation. No supervisor/service is deployed here.

JSON diagnostic results go to stdout; allowlisted structured events go to stderr. Exit 0
means success, 2 means failure. No raw SDK error descriptions, exception text or account
credentials are logged. Unknown config/parameter errors produce a generic operation_failed
event. Recheck local configuration and Windows terminal state; do not paste secret files
or raw account responses into chat. Never weaken freshness or mapping checks to force a pass.

Normal pytest and GitHub Actions exclude/skip native integration. Run explicitly only on
the prepared Windows host:

```powershell
uv run --no-sync pytest -m integration --mt5-integration --mt5-env-file .env -q
```

Without both opt-in and Windows, integration tests skip. With opt-in, missing explicit
environment file/expected identity/path fails setup. Tests use a native allowlisted boundary,
read account/exposure/history/specs and local temporary Parquet, and never submit orders.
Closed/stale quote or unavailable candle intervals are reported as skips; record skips as
unverified coverage and rerun during a valid session/with available history. Native tests
use the chosen terminal and may select symbols in Market Watch. Review all three symbols,
feed ages, calendar/anchor evidence and history completeness before considering any next
stage. Stop at read-only verification; Stage 2 needs a separate operator request.

SDK references: [initialize](https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py),
[UTC/history limits](https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesrange_py),
[tick reads](https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py),
[symbol specifications](https://www.mql5.com/en/docs/python_metatrader5/mt5symbolinfo_py),
[error codes](https://www.mql5.com/en/docs/python_metatrader5/mt5lasterror_py).
