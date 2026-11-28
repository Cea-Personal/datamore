# Stage 3 completion report

Date: 2026-10-16. Scope: operator Stage 3, multi-strategy research.
Stage 4 has not begun. Matrades remains untouched. No broker connection, trade,
account change, Telegram message or deployment was performed.

## Implemented functionality

- Six deterministic strategy families: trend pullback, key-level rejection, liquidity
  sweep/structure shift, BOS/retest, breakout continuation and mean reversion.
  Long and short synthetic cases cover every family.
- Versioned registry with all requested governance states, objective parameterized
  rules, sessions, protective geometry, partial/trailing policies, maximum holding,
  expiration and invalidation. Six DRAFT versions ship with no authorizations.
- Candidate selection reuses synchronized Stage 2 observations, requires known
  timestamp-valid evidence, and rejects stale/missing/conflicting context, wrong
  instruments/regimes, expired authorizations, changed versions/parameters/code,
  inadequate validation and unsupported current conditions.
- Exact strategy/version/instrument/mode approval and evidence bindings. Default
  selection rejects drafts; explicit research inspection cannot authorize execution.
  Opposing and duplicate exposure candidates are all rejected for portfolio review.
- Focused backtesting.py verification with fixed parameters and broker lot quanta;
  predeclared chronological development/OOS/optional fixed walk-forward holdouts;
  observed win rate, average win/loss, net expectancy, profit factor, drawdown,
  frequency, payoff/net R, costs and session/regime breakdowns.
- Explicit bid/ask spread envelope, notional/per-lot commissions, slippage fee,
  broker rollover calendar/DST/triple swaps, broker tick-grid rounding, margin checks,
  conservative intrabar ambiguity handling, partial exits, tighten-only trailing,
  holding/partition exits and structural/context invalidation exits.
- Data, implementation/dependency, specification, report and manifest references.
  Eligibility criteria are recomputed; flags alone do not establish validation.
  Development-only condition envelopes and predeclared joint session/regime groups
  prevent selection by searching attractive holdout subgroups.
- Offline scan/verify commands, structured JSON and Markdown research artifacts,
  immutable content-addressed directories and an append-only SQLite research index.
  Existing production configuration, journal schema and disabled execution adapters
  are preserved. No activation endpoint, optimizer, ML model or probability score
  was added.

## Files added or changed for Stage 3

| Location | Change |
|---|---|
| `src/codex_trading/strategies/__init__.py` | Independent research module boundary |
| `strategies/models.py` | Typed registry, approval, signal, plan, costs and evidence contracts |
| `strategies/registry.py` | Explicit version catalog and six draft definitions |
| `strategies/rules.py` | Closed-candle family predicates and session restrictions |
| `strategies/selection.py` | Approval/evidence/condition and conflict gates |
| `strategies/evidence.py` | Integrity hashes, metrics and eligibility criteria |
| `strategies/verification.py` | Existing-library replay and historical verification |
| `strategies/report.py` | JSON/Markdown artifacts and SQLite audit snapshots |
| `strategies/cli.py` | Offline `scan` and `verify` commands |
| `src/codex_trading/intelligence/models.py`, `structure.py` | Optional originating event-candle extremes, required for sweep-stop geometry |
| `config/strategies.json` | Explicit unapproved six-family manifest |
| `config/strategy-costs.example.json`, `strategy-plan.example.json` | Clearly labeled synthetic costs and illustrative prospective plan |
| `tests/strategies/` | Fixtures and selection, verification, evidence, CLI and persistence tests |
| `pyproject.toml` | `codex-strategies` entry point; no added runtime dependencies |
| `README.md`, `docs/architecture.md`, `docs/milestones.md`, `research/README.md` | Stage 3 scope, contracts, safety and operational requirements |
| `docs/STAGE_3_STRATEGY_ENGINE.md`, this report | Exact rules, commands, assumptions and completion evidence |

The shortened `strategies/` source paths above are under `src/codex_trading/`.
Earlier Stage 1/2 working-tree changes were preserved, not attributed to this stage.

## Tests executed and results

Local environment: macOS ARM64, CPython 3.12.7, installed backtesting.py 0.6.6.

| Check | Observed result |
|---|---|
| Baseline before Stage 3 | 327 passed, 16 Windows integration tests skipped |
| Full `pytest -q --cov=codex_trading --cov-report=term-missing` | **400 passed, 16 skipped** |
| New Stage 3 tests | **73 passing**, included in the total |
| Combined statement/branch coverage | **92%** |
| Stage 3 module statement/branch coverage | **91%** |
| Ruff lint and formatting | Passed |
| Strict mypy | Passed; 53 source files checked |
| Source and wheel package build | Passed using the configured Hatchling backend |
| Installed-wheel imports and new entry-point metadata/help | Passed from a separate temporary installation |
| Locked dependency synchronization | Passed offline with cached build dependencies and no build isolation |
| Draft manifest and example schema validation | Passed; zero authorizations |
| Existing offline configuration/status commands | Passed; PAPER, trading disabled, no broker/Telegram connection, zero production strategies |
| `git diff --check` | Passed |

The isolated offline synchronization attempt initially lacked Hatchling in its new
temporary cache. The no-isolation attempt then exposed a missing cached `editables`
import. Both were resolved by using already-present local build dependencies; no
project requirement or test was weakened. Fresh Windows installation and hosted
GitHub Actions were not executed here.

Coverage includes the whole package; unimplemented legacy protocols and guarded
error branches account for uncovered code. Passing correctness tests do not establish
financial profitability or production readiness.

## Real versus mocked integrations

Real local libraries exercised: backtesting.py, pandas, NumPy, ta, Pydantic, SQLite,
DuckDB and Parquet via the full regression suite. Research artifacts and audit
triggers were exercised on actual temporary files/databases. Tests covered fees,
bid/ask sides, partial accounting, timeouts, trailing, swaps/DST, tick-size differences,
off-grid data, gaps, margin shortage, chronological plans, replay causality, altered
evidence, version handling, unapproved rejection and conflicting exposure.

All market/account/cost fixtures and approval-gate performance records are explicitly
synthetic or mocked. No synthetic validation record was installed into production.
The original 16 native Windows MT5 tests remain opt-in and skipped on this host.
No real broker performance, historical economic coverage or forward trading result
was established. See `WINDOWS_MT5_INTEGRATION_TESTING.md` for separate read-only testing.

## Security and safety findings

- No broker order API or account-switching call is exposed by Stage 3.
- Every candidate has `executable=false`. It must still pass the complete future
  Trade Assurance and Portfolio Risk Engines before any execution stage.
- LIVE authorization and selection are blocked. DEMO execution remains disabled.
- Research output is never discovered or promoted automatically. Normal CLI selection
  rejects evidence inside research output and requires explicit reviewed files.
- Broker credentials are not required by this layer. CLI errors suppress raw exception
  and validation contents. No credentials or actual account identifiers were used.
- Hashes provide reproducibility/integrity checks, not source authentication or
  cryptographic operator authorization. Windows ACL separation remains necessary.

## Outstanding limitations

No strategy has demonstrated profitability or been approved. Inputs needed for a
meaningful validation run include actual complete broker history, verified symbol
specifications and historical costs, and point-in-time economic/news coverage.
Missing historical coverage stays unavailable rather than becoming a fabricated
absence of risk. The examples are not broker settings or historical results.

The verifier currently supports USD quote/account currency, fixed lots and market
entries at next open. It uses OHLC spread envelopes and fee-based slippage, not tick
execution reconstruction, queue/liquidity modeling or a continuously operating
paper broker. Intrabar ambiguity and entry-range violations make evidence ineligible.
Swap and contract assumptions need historical operator verification. Replay can be
slow over long archives. Subgroup drawdowns are realized-only; portfolio drawdown
uses mark-to-market equity with costs/swaps. Sample floors screen evidence and are
not proof of statistical significance; calibrated probabilities and full assurance
are outside Stage 3. Source hashes and preregistration timestamps need independent
operator records and access controls.

## Before the next stage

Review these contracts and limitations, perform the separately configured Windows
read-only checks, assemble real instrument-specific research inputs and preserve
predeclared plans and failed results. Evaluate each strategy/instrument/condition
scope independently; do not promote an in-sample result. Stage 4 must consume exact
version evidence and non-executable candidate contracts without bypassing portfolio
risk. No Stage 4 implementation or execution capability was started.
