# Stage 1 completion report

Date: 2026-10-12. Scope: offline Codex Trading project foundation only.

## Implemented functionality

Created an installable CPython 3.12 package with a resolved cross-platform dependency
lockfile, separate typed interfaces for every requested component, and explicit local
composition. Added validated settings/domain schemas, supported instruments, execution
modes, operator strategy manifest/registry, baseline assurance and portfolio-risk checks,
and a mandatory two-gate paper decision service.

The service records full typed input snapshots, both assessments, reasons, mode, UTC time,
configuration and input hashes. SQLite provides real transactions, append-only triggers,
configuration snapshots, foreign keys, unique signal IDs and retry idempotence. Parquet
datasets have source manifests, byte hashes and preserved pandas index cadence; reads
verify identity/content/rows before DuckDB queries. SMA/RSI calculations use real ta,
pandas and NumPy. Structured JSON logging suppresses raw text, exception details and
unapproved context fields. Offline CLI commands validate configuration, report static
status and explicitly initialize the local journal.

No strategy, automatic scanner, market feed, paper fill simulator, broker execution,
Telegram delivery or running service is included. PAPER_ACCEPTED records a hypothetical
decision only. The supplied manifest has zero strategies, spread limits are unset, and
the kill switch defaults to on. Matrades remains untouched and is not a dependency.

## Files changed

The pre-existing `Agents.md` was renamed to canonical `AGENTS.md`, preserving its rules
and adding the explicit foundation boundary. All other project files are new:

- Project/tooling: `pyproject.toml`, `uv.lock`, `.python-version`, `.gitignore`,
  `.env.example`, `README.md`, `.github/workflows/unit-tests.yml`.
- Operator configuration: `config/production.toml` (empty registry).
- Package: `src/codex_trading/__init__.py`, `__main__.py`, `models.py`, `config.py`,
  `logging.py`, `persistence.py`, `archive.py`, `decision.py`, `runtime.py`, `cli.py`.
- Components under `src/codex_trading/components/`: `__init__.py`, `market_data.py`,
  `fundamental.py`, `technical.py`, `structure.py`, `regime.py`, `strategies.py`,
  `research.py`, `scanning.py`, `assurance.py`, `risk.py`, `execution.py`, `positions.py`,
  `journal.py`, `monitoring.py`.
- Tests: `tests/conftest.py`, `test_models_config.py`, `test_assurance.py`, `test_risk.py`,
  `test_decision_journal.py`, `test_archive_indicators.py`, `test_execution_logging_cli.py`.
- Documentation: `docs/architecture.md`, `docs/deployment.md`, `docs/milestones.md`,
  this report and `research/README.md`.

An independent local Git repository was initialized on `main`. No commit, remote,
GitHub repository, push or deployment was created. `.venv`, build artifacts and caches
are local ignored files.

## Tests executed and results

Environment: macOS arm64, CPython 3.12.7, isolated `.venv` installed from `uv.lock` with
all applicable extras. Official MetaTrader5 is correctly skipped on macOS by its Windows
AMD64 marker; it is locked for the future Windows environment.

| Check | Result |
|---|---|
| `pytest -q --cov=codex_trading --cov-report=term-missing` | **129 passed**, 91% overall statement/branch coverage |
| `ruff check .` | Passed |
| `ruff format --check .` | Passed; 37 Python files formatted |
| `mypy` | Passed; 25 source files, strict configuration |
| `codex-trading check-config` | Passed in PAPER |
| `codex-trading --env-file .env.example check-config` | Passed; blank secrets ignored |
| `python -m codex_trading status` | Passed; trading/broker/Telegram false, zero strategies |
| `uv build --offline --no-progress` | Source distribution and wheel built successfully |
| GitHub Actions | Ubuntu/Windows CPython 3.12 workflow supplied; hosted jobs not executed |

Tests cover missing/stale/future evidence, unsupported symbols, invalid financial values
and signal geometry, approval boundaries, expiry, absent/excessive spread policy,
unknown exposure, per-trade/aggregate/daily/drawdown/position/margin limits, quote/currency
binding, kill switch, gate failures, journal failure, append-only persistence, idempotence,
invalid schema versions, unchecked Pydantic copies, research-path/symlink separation,
secret suppression, disabled adapters and real local archive/indicator/library operations.
Python socket connections are blocked by an automatic test fixture.

The initial test run found dotenv integer parsing and Parquet frequency metadata defects;
both were corrected in implementation and the original assertions were retained. Dependency
downloads required network permission, but application/test operation made no external
connection. PyArrow emitted sandbox CPU-cache probe diagnostics on its first import;
data operations and the final suite passed.

## Real versus mocked integrations

| Area | Evidence |
|---|---|
| SQLite | Real temporary on-disk database, reopen/commit/constraints/triggers tested |
| Parquet/PyArrow/DuckDB | Real writes, reads, content verification, SQL row count; synthetic OHLCV inputs |
| pandas/NumPy/ta | Real indicator computation; synthetic correctness inputs, no strategy performance claim |
| backtesting.py | Real offline no-order API smoke test on synthetic data; no empirical backtest or profitability claim |
| Assurance/portfolio engines | Real implementation with explicitly synthetic account/strategy fixtures |
| Failure injection | Mock gates/journal and simulated storage errors; labeled in tests |
| MT5 | Official package dependency declared/locked; no import, login, initialization, account query or order; disabled port only |
| Telegram Bot API | Configuration/protocol and disabled adapter only; no token use or sent messages |
| Fundamentals/structure/regime/scanner/protection | Typed interfaces only; no provider/model/position integration |
| GitHub | Workflow and local Git repository only; no remote/hosted execution |

## Security and safety findings

LIVE is rejected at settings and decision-service construction. DEMO decisions cannot
be accepted for execution, and MT5 submit is unconditionally disabled. Valid demo-evidence
test objects cannot enable it. Both gates precede durable paper acceptance. Critical
input absence/errors and active kill switch block acceptance; database errors cannot
return successful acceptance. Research never promotes itself to production.

Credentials are secret-typed and excluded from configuration repr, serialization, audit
snapshots and log events. The dotenv example has no credentials. No actual broker or
Telegram secrets were read or used. Runtime files and secrets are Git-ignored. Journal
queries are parameterized; archive IDs reject traversal and unsafe names. There is no
web frontend, AI execution tool, unnecessary infrastructure or Matrades dependency.

Approval references, claimed provenance and append-only triggers are application controls,
not cryptographic identity or hostile-admin tamper protection. A privileged host user can
replace files or bypass database triggers. Windows ACLs, backup/encryption/restore policy,
independent monitoring and supply-chain review remain operational requirements. No formal
penetration test or dependency-vulnerability audit was performed.

## Outstanding limitations

No actual prices, events, trading signals, win probabilities or profitable strategy have
been established. Structural evidence/readiness checks do not validate the economic
correctness of an analysis or execute a strategy's documented rules. Risk estimates are
inputs, not broker-derived calculations; provisional limits are not calibrated advice.
Lots, conversions, correlations, gap/slippage/financing risk, pending-order counts,
cashflow-adjusted peaks, realistic fills, reservations, concurrent allocation and restart
reconciliation need later implementation. No continuous unattended engine is running.

The official MT5 native package/terminal and hosted Windows CI were not exercised on this
Mac. Telegram delivery, provider reliability, production filesystem permissions and
off-host backups remain untested. The demo guard is structural scaffolding and needs
fresh actual account verification in a future adapter.

## Steps required before the next stage

Stop here. Stage 2 requires a separate operator request and an agreed read-only provider
scope, secure access/configuration for the existing Windows demo environment, broker
symbol/contract/session details and approved fundamental/calendar sources. Then implement
and validate read-only ingestion and complete account snapshots. Do not enable orders,
deploy an experimental strategy, start Matrades or proceed directly to DEMO/LIVE execution.
See `docs/milestones.md` for the staged acceptance criteria.
