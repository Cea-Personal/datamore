# MetaQuotes demo: fix and verify EURUSD/XAUUSD data access

This procedure addresses the operator's observed 2026-10-18 data: Windows UTC
23:51, EURUSD/XAUUSD raw ticks near 02:51, and no compatible BTCUSD instrument.
It does not connect to the server from development or enable trading.

## What changed

The adapter now accepts an explicitly declared IANA broker timestamp timezone and
an operator evidence reference. UTC remains the default. No automatic offset is
inferred from a tick, and the one-second clock tolerance and five-second quote
freshness bounds remain unchanged. Tick, candle, position, order and deal timestamps
are converted using the same source convention. History query bounds and guarded
DEMO pending-order expiration use the inverse encoding.

The `Europe/Helsinki` profile represents European EET/EEST: UTC+2 in winter and
UTC+3 in summer. It matches the current observed +3-hour difference. A MetaQuotes
representative described GMT+2 with daylight-saving adjustment in this
[2015 first-party discussion](https://www.mql5.com/en/forum/63796). That historical
statement and one current observation do not establish every server's full historical
timezone contract. Treat this as an explicitly selected demo profile, retain the
evidence reference, and verify the current conversion below. Do not apply it to
another broker/account without verifying that source's convention.

[IANA conversion](https://docs.python.org/3.12/library/zoneinfo.html) handles seasonal
offsets. Ambiguous repeated hours and nonexistent local timestamps fail closed.
Ranges may cross a DST transition when endpoints are unambiguous; each endpoint and
returned row uses its own offset. Daily/weekly candle closure and gap checks follow
the source clock grid, including 23/25-hour days. Ambiguous intraday history remains
unavailable rather than being assigned an invented fold. Timezone changes invalidate
the old history policy digest so history validated under the wrong clock is not reused.

## 1. Apply the update

Keep the worker stopped and MT5 open on its existing demo account. Copy
`codex-metaquotes-time-fix.zip` into the existing Windows project folder and run:

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
Expand-Archive -LiteralPath '.\codex-metaquotes-time-fix.zip' -DestinationPath '.' -Force
```

The update contains source, tests, the configuration example and documentation.
It does not include `.env.windows`, credentials, runtime state or strategy approvals.
The existing locked environment already includes `tzdata` through pandas.

## 2. Declare this demo's source-clock profile locally

```powershell
notepad.exe .env.windows
```

Add or replace these two lines, keeping only one copy of each key:

```dotenv
CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_ZONE=Europe/Helsinki
CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_REFERENCE='MetaQuotes-Demo EET/EEST profile; observed UTC+03 on 2026-10-18; demo verification'
```

Keep `CODEX_TRADING_MODE=PAPER`, account identity, terminal path and other settings
unchanged. Keep the original freshness limits. This edits this project's interpretation
of source timestamps; it does not alter MT5 or Windows time settings. Existing process
environment values override dotenv values, so the diagnostic must show the selected
profile before accepting the result. Do not print the environment or share the env file.

## 3. Run offline checks first

```powershell
.\.venv\Scripts\python.exe -m pytest -m 'not integration and not calendar_integration' -q
if ($LASTEXITCODE -ne 0) { throw 'Offline checks failed; keep startup disabled.' }
```

The baseline and native collection counts are recorded in this update's local test
results. Native tests remain opt-in; deselection does not verify a Windows terminal.

## 4. Compare the raw and normalized clock

If the output lists EUR-denominated shares as EURUSD candidates, or no gold candidate,
apply the [symbol discovery correction](WINDOWS_SYMBOL_MAPPING_TROUBLESHOOTING.md)
first. A null `configured_override` is an effective setting, not proof that the
intended line was saved in the file used by that process. Gold identity must be
established from actual catalog metadata before two-instrument acceptance.

```powershell
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-clock --symbol EURUSD
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-clock --symbol XAUUSD
```

For both instruments, require:

- `broker_time_zone` is `Europe/Helsinki` and the evidence reference is present.
- `normalized_tick_utc` is near `windows_utc`, with `status` `WITHIN_CLOCK_BOUNDS`.
- `normalized_tick_minus_windows_seconds` is between -5 and +1 under the original
  policy. A raw difference near +10800 seconds can remain visible for this observation;
  `tick_utc` is the legacy raw encoded timestamp, not the normalized UTC field.

`executable: false` and `trading_enabled: false` are expected diagnostic labels,
including when the clock comparison succeeds. They are not error messages.
Clock success alone does not establish valid spreads, sessions or trading approval.
If normalized ticks are stale/future, stop and investigate; do not widen the limits.

## 5. Check actual quote retrieval

```powershell
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-quote --symbol EURUSD
if ($LASTEXITCODE -ne 0) { throw 'EURUSD quote not verified.' }
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-quote --symbol XAUUSD
if ($LASTEXITCODE -ne 0) { throw 'XAUUSD quote not verified.' }
```

Require a current normalized tick with positive bid and ask >= bid. Unknown session
status remains unknown and is not executable evidence. If the intended symbols are
already in Market Watch, quote retrieval does not need selection changes. These
commands never submit orders. Keep the existing terminal/account open throughout.

## 6. Run the scoped Windows integration suite

The original suite still collects 16 tests by default. This server's explicitly
selected two-instrument scope collects **14** tests; it is not three-instrument
acceptance. Account health and all open positions/pending orders remain checked.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/integration/test_mt5_windows.py --mt5-symbols EURUSD,XAUUSD --collect-only -q
.\.venv\Scripts\python.exe -m pytest tests/integration/test_mt5_windows.py --mt5-integration --mt5-env-file .env.windows --mt5-symbols EURUSD,XAUUSD -vv -ra --tb=short --no-showlocals
```

Require **14 passed** during an active feed before recording complete acceptance
for this scope. Skips for stale/closed markets or unavailable history remain pending
verification; do not count them as passes. BTCUSD remains unsupported on this server.
This option scopes tests only; it does not activate strategies or reconfigure the worker.

## 7. Record the result

Retain UTC time, the declared profile/reference, normalized clock diagnostics and
pytest's final summary locally. Exclude credentials and raw account identifiers.
Confirm position/order times against known terminal records when any are present;
empty account history cannot establish those timestamp semantics on a real terminal.
Also verify the declared timezone against the actual demo's next seasonal change
before treating its longer-term convention as established.

The fix is locally implemented and mock-tested. Actual Hetzner/MT5 acceptance remains
operator work. PAPER/DEMO execution approval, source coverage, strategy evidence and
portfolio checks remain separate prerequisites; LIVE execution stays disabled.

## Local validation and compatibility

On 2026-10-19, the complete offline suite passed **751 tests**, with 21 native cases
deselected. Ruff lint/format checks passed and strict mypy passed for 100 source files.
Default native collection remained 16 cases; the explicit EURUSD/XAUUSD scope collected
14. Invalid duplicate instrument selections were rejected before terminal access.
All terminal/native responses in these checks were mocks; no broker, Windows server,
account configuration, order, notification or deployment was changed.

Candles now carry an optional UTC `closed_at` value for a declared broker-local clock.
Legacy UTC candles without this field remain readable. Storage, analysis, structure,
charts and chronological strategy verification use the recorded close boundary. A
25-hour candle cannot enter replay after only 24 hours. Update the supplied components
together; an older reader cannot interpret the added field. Reverify affected research
and validation artifacts before any operator strategy approval. No strategy was activated.
