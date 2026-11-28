# Codex Trading

Current repair status: [24 October repairs](docs/IMPLEMENTATION_REPAIRS_2026-10-24.md).
Operator action: [export Windows historical data](docs/WINDOWS_RESEARCH_DATA_ACCESS.md).

The [24 October implementation audit](docs/IMPLEMENTATION_AUDIT_2026-10-24.md) records
the remaining execution defects and research/deployment gaps. Passing component tests
do not establish a completed autonomous trader or validated strategy performance.

For the existing Windows setup, start with the
[current Windows organization guide](docs/WINDOWS_CURRENT_INSTALLATION.md).
Keep one active project and preserve the existing environment, account configuration
and runtime data. The consolidated current code bundle supersedes the incremental
update ZIPs; do not replay every old patch or rerun initialization to organize folders.

The [PAPER preparation guide](docs/WINDOWS_PAPER_QUICK_START.md) describes first-time
preparation and protected observation. See [data sources and plugin evaluation](docs/FINANCE_DATA_SOURCES.md).

The optional [Forex Factory calendar integration](docs/FOREX_FACTORY_INTEGRATION.md)
adds standalone read-only collection, incremental/resumable historical backfills,
legacy archive import and UTC evidence for the existing intelligence engine.
It is disabled by default, requires explicit network opt-in, and does not replace
central-bank releases, broader news or Bitcoin-specific news coverage. Check its
configuration offline with `python -m codex_trading.calendar check`.

An independent Python trading system foundation and read-only MT5 adapter for EURUSD,
XAUUSD and BTCUSD.
Capital preservation and reproducible decisions take priority. Matrades is a separate,
paused project and is not imported, changed or required.

**Stages 1–8 have component implementations and passing local mocked tests.** The system includes read-only MT5 data,
market intelligence, multi-strategy research, trade assurance, portfolio risk, PAPER and
explicitly guarded DEMO execution, Windows operations tooling and read-only Codex research.
LIVE is disabled in code. All shipped strategies remain drafts with no authorizations;
initial configuration blocks new entries. No real broker order, Telegram message or
Hetzner deployment was performed during development.

## Quick start

Use CPython **3.12**; MT5 reads require **Windows x86-64** with the official
MetaTrader5 package and a local MT5 terminal. macOS/Linux can develop and test the
offline foundation. The [official MT5 package](https://pypi.org/project/metatrader5/)
publishes a CPython 3.12 Windows x86-64 wheel (checked 2026-10-12).

From this directory, with [uv](https://docs.astral.sh/uv/):

```sh
uv sync --locked --extra dev --extra research
uv run --no-sync codex-trading check-config
uv run --no-sync codex-trading status
uv run --no-sync codex-trading init-db
uv run --no-sync pytest
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy
```

Optional environment configuration:

```sh
cp .env.example .env
uv run --no-sync codex-trading --env-file .env check-config
```

Environment variables override defaults; explicit Settings constructor arguments override
environment variables. A dotenv file is read only when explicitly supplied. Blank secret
entries are ignored. Unknown dotenv keys and unknown model fields are rejected. Settings
errors are suppressed by the CLI to avoid leaking credentials; use the schema and example
to review field names and types. Exit code 0 means the command succeeded, 2 means it failed.

`check-config`, `status` and `init-db` remain offline. Status is configuration status;
use the explicitly configured `mt5-health` command on Windows for observed terminal and
broker health. The separate `codex-worker` and `codex-supervisor` commands are documented
in the Windows operations runbook; running foundation status does not start them.

## Windows MT5 verification

Follow [Windows setup and read-only verification](docs/mt5-windows.md) before running:

```powershell
uv sync --locked --all-extras
uv run --no-sync codex-trading --env-file .env mt5-health
uv run --no-sync codex-trading --env-file .env mt5-symbols
uv run --no-sync codex-trading --env-file .env mt5-spec --symbol EURUSD
uv run --no-sync codex-trading --env-file .env mt5-account
uv run --no-sync codex-trading --env-file .env mt5-positions
```

The adapter attaches to the terminal's existing account and verifies the expected login
and server before and after each read. It never calls login, order_check or order_send.
Diagnostic output redacts login/server into account/server references. Symbols are
discovered from broker currency metadata; ambiguous mappings require an operator override.

## What works

- Typed, validated settings and domain contracts with Decimal money and aware UTC time.
- Separate ports for each requested component, an operator-owned strategy registry,
  baseline trade assurance and portfolio risk, and a mandatory two-gate decision service.
- An append-only SQLite journal containing decision inputs, provenance, hashes, reasons
  and both gate results. Repeated identical signal submissions return the original record.
- An immutable Parquet archive with content-hash verification and real DuckDB queries.
- SMA/RSI computations with pandas, NumPy and the `ta` library (TA-Lib equivalent);
  indicators do not imply profitable signals.
- Safe structured JSON logging, offline CLI, pytest infrastructure and Linux/Windows CI.
- A lazy, allowlisted Windows MT5 boundary with bounded recovery; normalized account,
  positions, pending/historical orders and deals; broker specifications, fresh quotes,
  eight candle timeframes and bounded tick reads. No stale price cache is used.
- Candle validation, immutable decimal-preserving Parquet chunks, verified hashes and a
  transactional SQLite download catalog for incremental synchronization and resume.
- Six deterministic strategy families, an auditable version/authorization manifest,
  fail-closed candidate selection and chronological historical verification using
  backtesting.py. All shipped strategies are drafts; research artifacts cannot activate them.
- Independent trade assurance verifies exact-version evidence, confirmed setup rules,
  supported conditions, empirical net outcomes and fresh broker inputs, then persists
  its report. A positive result grants risk review only; the portfolio and execution gates
  remain mandatory.

The official Python SDK does not expose trading-session schedules. Availability is
`UNKNOWN` until a broker-verified, account/server-bound calendar is configured; diagnostic
quotes may show UNKNOWN, but the foundation quote port fails closed. Completeness also
stays explicit when the session calendar or UTC bar-grid anchor is unverified. Broker
history depth and actual Windows terminal behavior must be verified on Hetzner.

`PAPER_ACCEPTED` means a hypothetical candidate passed foundation checks and was durably
journaled. It is **not a simulated fill, an order, a position, P&L or a validated strategy**.
Stage 6 provides a separate persistent PAPER simulator and shadow portfolio; it does not
turn the legacy PAPER_ACCEPTED result into a fill. The shipped strategy registry has six
drafts and no activations; spread/account bindings and costs need operator configuration.

Risk limits are conservative defaults, not calibrated recommendations. Stage 5 calculates
account-currency stop loss/margin through MT5, rounds volume down and reserves risk atomically.
Actual broker sizing, costs, fills, session behavior and recovery still require Windows/DEMO
acceptance; stops cannot guarantee a maximum loss through gaps.

## Continuous operation and research

- `portfolio/`: broker-reconciled equity, cashflow-adjusted drawdown, sizing, concentration,
  stress/margin limits, persistent locks and concurrent reservations.
- `execution/`: candle-close scanner, assurance/risk gates, durable order state, reconciliation,
  simulated positions and independently demo-verified native execution. No LIVE capability.
- `operations/`: same-user Windows session supervision, locks, graceful stop, redacted alert
  queue, optional Telegram delivery, health, backups and fail-closed recovery.
- `ai/` and `.agents/skills/`: signed one-way projections, authenticated read-only stdio MCP,
  five skills, JSON/Markdown/chart reports and five prepared timezone-aware workflow schedules.

```sh
uv run --no-sync codex-worker --check
uv run --no-sync codex-ai-report --next-runs
```

These are offline configuration/schedule checks. Follow the runbook before starting a worker.
Windows reboot recovery requires an interactive user session; no automatic Windows login is
configured. The AI bridge needs an explicitly provisioned read-only data transfer from Windows
to the actual Codex host. Prepared schedules are disabled; no external automation was activated.


## Documents

- [Architecture and component contracts](docs/architecture.md)
- [Stage 2 market intelligence, definitions and report commands](docs/STAGE_2_MARKET_INTELLIGENCE.md)
- [Stage 3 strategy rules, evidence gates and research commands](docs/STAGE_3_STRATEGY_ENGINE.md)
- [Stage 3 completion report](docs/STAGE_3_COMPLETION_REPORT.md)
- [Stage 4 assurance policy, inputs and commands](docs/STAGE_4_TRADE_ASSURANCE.md)
- [Stage 4 completion report](docs/STAGE_4_COMPLETION_REPORT.md)
- [Stage 5 portfolio risk](docs/STAGE_5_PORTFOLIO_RISK.md)
- [Stage 6 continuous execution](docs/STAGE_6_EXECUTION.md)
- [Windows deployment, monitoring and recovery](docs/WINDOWS_OPERATIONS_RUNBOOK.md)
- [Stage 8 Codex skills, private read tools and schedules](docs/STAGE_8_CODEX_INTELLIGENCE.md)
- [Stages 5–8 completion and acceptance status](docs/STAGES_5_TO_8_COMPLETION_REPORT.md)
- [Earlier foundation configuration reference](docs/deployment.md)
- [Windows MT5 setup, diagnostics and history storage](docs/mt5-windows.md)
- [Milestones and acceptance criteria](docs/milestones.md)
- [Codex research workflow](research/README.md)
- [Read-only MT5 Stage 1 completion report](docs/mt5-stage-1-report.md)
- [Earlier foundation completion report](docs/stage-1-report.md)
- [Project rules](AGENTS.md)

The checked-in lockfile records dependency resolution. GitHub Actions is configured;
remote repository creation, pushes and hosted workflow execution require separate work.
