# Operator Stage 1 completion report — read-only MT5

Date: 2026-10-12. Scope: read-only MT5 adapter, validated candle history storage and
explicit Windows diagnostics/integration tests. The earlier foundation report is preserved
in `stage-1-report.md`; this report uses the operator's current stage numbering.

## Implemented functionality

- Lazy official MT5 integration for CPython 3.12 on Windows AMD64, explicit terminal path,
  connection/shutdown, terminal versus broker health, and expected account/server checks
  before and after reads. No login/account switching or trading APIs are exposed.
- Broker symbol discovery for EURUSD, XAUUSD and BTCUSD using base/profit currency
  metadata, suffix/alias handling, ambiguity rejection and validated operator overrides.
- Fresh bid/ask quotes, broker-reported and calculated spreads, available bounded tick
  reads, M1/M5/M15/M30/H1/H4/D1/W1 OHLC candles, tick and nullable real volume.
- Specifications for point/digits, contract size, tick size/values, volume min/max/step,
  stop/freeze levels, trade mode, supported order types and broker flag bitmasks.
- Stable typed account identity/trade-mode/balance/equity/margin/currency/permission
  snapshots and all positions, pending orders, historical orders and historical deals.
  Noncanonical instruments and cash movements are retained. Source identity and UTC
  collection/event timestamps accompany normalized observations. Broker cent-account
  currency labels are preserved without assuming a supported FX conversion.
- Verified timezone-aware session calendars with holidays, validity and server/symbol
  binding. Missing evidence explicitly returns UNKNOWN; the foundation quote port fails
  closed. No broker calendar is invented.
- UTC normalization, finite price/volume/OHLC checks, duplicates/order/gap detection,
  incomplete-candle exclusion, stale/future quote checks, invalid spreads, market closure,
  wrong account/mapping rejection, typed request errors and bounded IPC/timeout recovery.
- Immutable decimal-preserving Parquet chunks and transactional per-series SQLite
  download catalogs. Metadata includes broker/account/server references, symbol/timeframe,
  interval, UTC collection time, completeness, gaps, row count and source/payload/policy
  hashes. Verified coverage is resumed; only uncovered/incomplete or policy-changed
  intervals are fetched. File/write failures cannot advance download checkpoints.
- Eleven explicit read-only diagnostic commands, secret-safe JSON logs, socket-blocked
  unit tests, separately gated Windows terminal tests and updated unit CI.

## Files changed

Added:

- `src/codex_trading/mt5/`: `__init__.py`, `adapter.py`, `backend.py`, `diagnostics.py`,
  `errors.py`, `history.py`, `policy.py`, `quality.py`, `schemas.py`, `sessions.py`.
- `tests/mt5/`: `__init__.py`, `conftest.py`, `fake.py`, `test_boundaries.py`,
  `test_connection_market.py`, `test_history_quality.py`, `test_history_storage.py`,
  `test_records_diagnostics.py`.
- `tests/integration/test_mt5_windows.py`.
- `config/mt5-sessions.example.json` (intentionally empty), `docs/mt5-windows.md`, this report.

Updated:

- `AGENTS.md`: retained project rules and set the explicitly requested read-only scope.
- `.env.example`, `pyproject.toml`, `.github/workflows/unit-tests.yml`.
- `src/codex_trading/config.py`, `cli.py`, `logging.py`.
- `tests/conftest.py`, `tests/test_execution_logging_cli.py` (retained lazy-import assertion
  while permitting an already imported SDK during separately enabled integration runs).
- `README.md`, `docs/architecture.md`, `docs/deployment.md`, `docs/milestones.md`.

The existing dependency lock and disabled execution/risk/strategy implementations are
unchanged. No files outside Codex Trading were changed. No remote push, PR or deployment
was performed. Local build artifacts and test caches remain Git-ignored.

## Tests executed and results

Environment: macOS arm64, CPython 3.12.7, project virtual environment and locked applicable
extras. The official native package is platform-gated and was not imported or connected.

| Check | Result |
|---|---|
| `pytest -q --cov=codex_trading --cov-report=term-missing` | **257 passed, 16 skipped**, 93% combined statement/branch coverage |
| Existing foundation regressions | All original 129 tests preserved and passing |
| Added adapter/unit cases | 128 passing cases, including every instrument/timeframe combination |
| Windows terminal cases | 16 skipped; require Windows, explicit flag and protected configuration file |
| `ruff check .` | Passed |
| `ruff format --check .` | Passed |
| `mypy` | Passed; strict checks on 35 source files |
| `uv sync --locked --all-extras --offline` | Passed using local cache; no lockfile change |
| `uv build --offline` | Source distribution and wheel built successfully |
| Installed wheel smoke checks | Offline config, `.env.example`, status and missing-identity MT5 failure passed; no native SDK import |
| `git diff --check` | Passed |
| Hosted GitHub Actions / actual Hetzner reads | Not executed here |

Tests cover identity switches during reads, bounded transient recovery, permanent failures,
credential suppression, native-wrapper allowlists, symbol ambiguity/override validation,
freshness/clock inconsistencies, all requested timeframes/markets, leading/interior/trailing
gaps, duplicates/malformed candles, forming bars, closed sessions, holiday/DST cases,
tick bounds, account records, cash deals, source/redacted-schema round trips, incremental
extension, crash/interruption resume, incomplete retry, changed policy/mapping, nullable
volumes, disk failure, corrupted/missing Parquet, orphan files and unchecked future batches.
Operational retry/quote changes are tested to preserve existing candle checkpoints.
Original test assertions were preserved; failures were fixed in implementation.

## Real versus mocked integrations

| Integration | Evidence |
|---|---|
| MT5 account/market/order-history reads | Synthetic SDK backend and fake native module in unit tests; no real broker observations |
| Official Windows SDK/terminal | Production allowlisted implementation and opt-in tests supplied; actual operation unverified here |
| SQLite history catalog | Real temporary files, transactions, checkpoints and reopen/resume checks |
| Parquet/pandas/PyArrow | Real local writes/reads/hash verification/decimal and nullable-volume round trips with synthetic data |
| Session calendar | Real deterministic ZoneInfo logic; synthetic test schedules, no actual broker hours claimed |
| Failure recovery | Injected connection/timeouts, wrong accounts, disk faults and corrupt files |
| GitHub | Unit workflow updated; no hosted run or deployment |
| Telegram, execution, strategies | No new integration or activation; execution remains disabled |

## Security and safety findings

No actual credentials were read or used. Secrets remain excluded from settings/DTO
serialization and repr. Logs accept known events and typed error kinds; raw SDK descriptions,
exceptions and account payloads are suppressed. Diagnostic output/storage use account and
server pseudonyms, not raw login/server. Pseudonyms are not encryption or authentication.

Native operation allowlists contain only lifecycle/read calls and Market Watch selection.
There is no order_send, order_check, login/account-switching, cancellation or position
modification path. LIVE remains rejected; DEMO order execution remains unavailable.
No current-price cache exists. Unknown session or failed freshness prevents the foundation
quote port from supplying an executable observation. No market data is automatically
connected to a strategy or trading loop. Research cannot activate production configuration.

Historical coverage requires a committed catalog record and verified data. Future ranges,
forming bars and corrupted files cannot silently count as complete history. Parameterized
SQL and path containment checks guard catalog/file access. Single-writer operation is required.
Host ACLs and protected backups remain necessary; a privileged local user can rewrite both
data and hashes. No penetration test or dependency-vulnerability audit was performed.

## Outstanding limitations

- Actual Hetzner account identity, native SDK/terminal compatibility, broker symbol
  products, history depth, feed latency and permission behavior have not been observed.
- Python MT5 exposes no session-calendar enumeration. Operator-sourced broker calendars
  and bar anchors are required for verified sessions and COMPLETE coverage. The empty
  example never asserts market hours. Fundamental/news calendars are outside this scope.
- Fixed UTC grids must be validated per broker/period. Seasonal D1/H4/W1 grid changes
  require separate verified periods/anchors; there is no automatic broker-time inference.
- Unknown-calendar gaps remain potential gaps and may be retried. Historical availability
  is constrained by broker retention and terminal settings. No missing candles are imputed.
- Tick reads are bounded and returned on demand; automatic tick-history archival is not
  included. Parquet synchronization stores validated candles with completeness metadata.
- Account/positions/orders/deals read across calls are not an atomic portfolio snapshot;
  canonical row classification requires verified mappings in that adapter instance.
- Native SDK calls are synchronous. Retry count/initialize timeout do not bound a hung
  history call; unattended supervision, process isolation and automated backup/retention
  remain later work. Row limits are checked after native allocation.
- There is no continuous trading process, strategy validation, sizing/margin estimator,
  execution/protective management, Telegram delivery or claimed trading performance.

## Steps required before any next stage

1. Follow `mt5-windows.md` on the independent Windows terminal/user environment. Configure
   expected identity locally, then run health/account/symbol/spec/position diagnostics.
2. Verify all three broker products, session/holiday schedules, UTC candle grids, spread
   limits and history availability. Resolve unexpected gaps/staleness/identity failures.
3. Run the explicit Windows integration command, record observed results and skips, rerun
   unavailable market cases, and test backup/restore in the chosen local storage directory.
4. Request and define operator Stage 2 separately. No next-stage work is authorized or
   started by this implementation. Do not enable orders, deploy services or change Matrades.
