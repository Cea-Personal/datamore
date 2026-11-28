# Windows MT5 clock and mapping diagnostics

The quote rejection at `current_quote()`'s future-timestamp check means the broker
tick is ahead of the worker's UTC clock by more than the configured tolerance.
`w32tm /query /status` reports Windows synchronization state; a synchronized status
does not by itself explain the difference between an MT5 tick and Windows time.
The last synchronization time is displayed in Windows local time. Do not compare
that display directly with an ISO UTC date or infer an offset from root delay.

An explicit source-timezone correction and two-instrument acceptance procedure is
now available in [the MetaQuotes demo fix guide](WINDOWS_METAQUOTES_TIME_FIX.md).
`broker_time_zone` defaults to UTC; a non-UTC override requires an operator reference.
The diagnostic preserves raw encoded timestamps and adds `normalized_tick_utc` and
`normalized_tick_minus_windows_seconds`. Its status is based on the normalized time.

## Run the read-only comparison

Keep the intended MT5 terminal open on its existing account. From the Windows project
root, after applying the diagnostic update:

```powershell
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-clock
```

Use the same env file as the failing integration tests. No password is needed.
`--symbol EURUSD` or another supported instrument limits the output to one market.
The output contains broker symbol names, currency metadata, configured overrides,
UTC observation/tick timestamps and diagnostic statuses. It excludes account identity,
broker server, credentials, positions, balances and terminal filesystem paths.

`tick_minus_windows_seconds` is the raw encoded timestamp minus Windows UTC at receipt.
With a declared broker-local profile, use `normalized_tick_minus_windows_seconds`
for clock/freshness interpretation:

- Positive: tick appears in the future. `FUTURE_TICK` means it exceeds the unchanged
  configured clock tolerance. Investigate Windows accuracy and broker time semantics.
- Negative: tick is older than the receiving clock. `STALE_TICK` means it exceeds
  the unchanged quote freshness bound; check feed availability and actual sessions.
- `INCONSISTENT_TICK_TIMESTAMPS`: broker seconds and milliseconds disagree by at
  least one second. Both converted timestamps are displayed for investigation.
- `LOCAL_CLOCK_MOVED_BACKWARDS`: Windows UTC moved backwards during this request.
- `SYMBOL_MAPPING_UNRESOLVED`: the compatible candidates and optional override do
  not identify exactly one product. Inspect the returned names and metadata before
  editing `CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES` locally. An empty candidate
  list cannot be fixed by guessing a name or mapping BTC/USDT to BTC/USD.
- `WITHIN_CLOCK_BOUNDS`: only the timestamp bounds match. This is not executable
  price evidence, a session check or permission to trade.

Every result has `executable: false`; no bid/ask prices are returned. The command
reuses the existing adapter and SDK allowlist, independently checks account identity
before and after requests, and never calls `mapping()` or `symbol_select()`. It does
not add Market Watch symbols, login, switch accounts or submit/modify/close trades.
As with other diagnostics, initialization can launch the configured terminal if it
is not already running; keep it open on the intended existing account.

## Resolve the evidence, then rerun acceptance

Do not change Windows display timezone, increase clock tolerance, or add an inferred
broker offset merely to make tests pass. A timezone setting is not a clock correction.
Even a difference near an exact hour needs independent verification. This command
does not configure Windows Time or change production timestamp normalization.

If the clock relationship or broker timestamp semantics remain unresolved, leave
new entries disabled. Preserve the diagnostic output locally, inspect the broker
specification/source timestamp evidence, and establish the cause before changing code
or time synchronization settings. Do not share env files or raw account dumps.

After verified remediation, rerun the original 16 tests without changing their checks:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/integration/test_mt5_windows.py --mt5-integration --mt5-env-file .env.windows -vv -ra --tb=short --no-showlocals
```

The diagnostic command reports observations, so a successful exit does not certify
acceptance when a market reports `FUTURE_TICK`, stale data or unresolved mapping.
Malformed data, failed requests and account identity changes still return a fixed,
redacted error and a nonzero exit status.

References:

- [Microsoft Windows Time diagnostics](https://learn.microsoft.com/en-us/windows-server/networking/windows-time-service/windows-time-service-tools-and-settings)
- [MetaQuotes tick retrieval](https://www.mql5.com/en/docs/python_metatrader5/mt5symbolinfotick_py)
- [MetaQuotes UTC timestamp guidance](https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py)

Local regression tests use mocked MT5 data. No Windows, broker or time-server
acceptance is claimed by this update. Actual terminal results remain operator work.

Local validation on 2026-10-19: 140 MT5 unit tests passed; the complete offline
suite passed with 726 tests and 21 explicitly native cases deselected. Ruff lint,
format checks and strict mypy passed. Twelve added cases cover CLI dispatch,
future/stale ticks without relaxing existing gates, unknown mappings, Market Watch
non-mutation, inconsistent timestamps, backwards clock movement, malformed tick
redaction, account changes and all-instrument output. No terminal was contacted.
