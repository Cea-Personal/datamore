# Stage 4 completion report

Date: 2026-10-16. Scope: operator Stage 4, Trade Assurance Engine.
Stage 5 has not begun. No broker connection, order, account change, Telegram message
or service deployment was performed. Matrades remains untouched.

## Implemented functionality

The new `codex_trading.assurance.engine.TradeAssuranceEngine` evaluates a Stage 3
candidate through independently recorded evidence, setup, conditional and execution
checks. Its only positive decision is APPROVE_FOR_RISK_REVIEW. Every report remains
non-executable and is committed before return.

- Retrieves the exact strategy/version/instrument validation record and checks
  specification/report/code hashes, operator authorization, data quality, costs,
  sample size, after-cost expectancy/profit factor, payoff, drawdown, independent
  holdout stability, evidence age and expiration. Report flags alone are insufficient.
- Recomputes deterministic setup rules using confirmed, timestamp-valid Stage 2
  observations. Altered candidates, AI descriptions, conflicting instruments/regimes,
  unsupported higher-timeframe context, replay inputs and expired next-open triggers
  cannot establish setup validity. Current economic coverage is independently checked.
- Evaluates fixed session/regime/direction samples without searching profitable small
  subgroups. Uses development-only volatility, ADX, volume, spread, level-distance and
  event support. Unsupported conditions block risk review.
- Calculates conservative expected net R from variable observed outcomes, retaining
  partial/time-based returns, current entry/target geometry and verified costs. It
  rejects nonpositive expectancy even for a high historical win rate. Reproducible
  moving-block bootstrap uncertainty is distinct from descriptive historical win-rate
  intervals. Missing evidence is not replaced by invented values.
- Returns PROBABILITY_NOT_ESTABLISHED with null conditional probability. No adequate
  real model dataset exists, no calibrated model was trained, and no ML dependency was
  added. Uncalibrated or merely claimed calibrated external percentages are not used.
- Checks existing Stage 1 quote/specification/account/health DTOs, broker symbol and
  account/currency binding, bid/ask and spread consistency, quote freshness after
  confirmation, entry range, protective geometry/tick grid, stop/freeze restrictions,
  order-type/direction support, broker schedule, permissions and verified current costs.
  DEMO risk review also checks the independent account trade-mode snapshot.
- Produces A/B/C/BLOCKED evidence grades and the four requested decisions. Default A
  policy requires unavailable calibrated probability evidence; B can use sufficient
  empirical evidence. Neither grade is a winning probability or execution permission.
- Persists complete requests, considered exact-version evidence, manifest/policies,
  source timestamps, integrity hashes, layer findings and results in an append-only
  SQLite journal. Adds JSON/Markdown reports and an offline CLI. Storage failure
  prevents returning a successful result; internal assessment errors become persisted
  blocked rejections. Unrelated/unknown database schemas fail closed.

## Files changed for Stage 4

| Files | Purpose |
|---|---|
| `src/codex_trading/assurance/__init__.py` | Independent assurance boundary |
| `assurance/models.py` | Policies, current-cost bindings, requests, reports and audit contracts |
| `assurance/engine.py` | Evidence/setup/conditional/authorization/EV orchestration and rating decisions |
| `assurance/execution.py` | Pure read-only checks against existing Stage 1 DTOs |
| `assurance/statistics.py` | Empirical cost/entry/target stress, block bootstrap and descriptive Wilson interval |
| `assurance/store.py` | Durable SQLite audit, application/schema guards, input/report integrity checks |
| `assurance/cli.py` | Offline assessment and JSON/Markdown export |
| `src/codex_trading/strategies/models.py` | Optional development execution context; chronological outcome requirement |
| `strategies/rules.py` | Measured reference-level price/distance for conditional validation |
| `strategies/selection.py` | Direction included in fixed session/regime evidence scope |
| `strategies/verification.py` | Development-only spread/level/event context in new validation records |
| `config/assurance.json` | Conservative unbound default policy; no account or spread approval |
| `tests/assurance/` | Synthetic fixtures, engine/statistics/scope/execution/audit/CLI tests |
| `pyproject.toml` | `codex-assurance` entry point; no new runtime dependency |
| `AGENTS.md` | Current Stage 4 scope and continued execution prohibition |
| `README.md`, `docs/architecture.md`, `docs/milestones.md` | Stage boundary and integration documentation |
| `docs/STAGE_4_TRADE_ASSURANCE.md`, this report | Exact policy, commands, assumptions and completion evidence |

Shortened source paths above share `src/codex_trading/`. Earlier working-tree changes
were preserved. The existing MT5 adapter, operational foundation journal schema,
production strategy configuration and disabled execution adapters were not replaced.
The earlier foundation assurance port remains explicitly structural scaffolding;
subsequent portfolio integration must consume the new persisted assurance contract.

## Tests executed and results

Environment: local macOS ARM64, CPython 3.12.7. Broker/network access was blocked in
offline tests. The test fixtures explicitly contain synthetic market/account/evidence
values; they are not actual performance records.

| Check | Observed result |
|---|---|
| Stage 4 starting baseline | 400 passed, 16 Windows integration tests skipped |
| Full `pytest -q --cov=codex_trading --cov-report=term-missing` | **466 passed, 16 skipped** |
| New assurance tests included above | **66 passed** |
| Overall statement/branch coverage | **92%** |
| Assurance module statement/branch coverage | **95%** |
| Ruff lint and formatting | Passed |
| Strict mypy | Passed; 60 source files |
| Locked environment synchronization | Passed offline with cached build dependencies and no build isolation |
| Source distribution and wheel | Built successfully with configured Hatchling backend |
| Separate installed-wheel import/metadata/CLI checks | Passed; new entry point and unbound policy verified |
| `codex-assurance --help` | Passed |
| Existing offline `check-config` / `status` | Passed: PAPER, no broker/Telegram connection, trading disabled, zero active production strategies |
| `git diff --check` | Passed |

Tests include the requested validated setup, attractive setup without evidence, negative
EV, uncalibrated prediction, OOD conditions, stale price, expiry, inadequate R/R, excessive
spread, missing calendar and conflicting observations. Additional cases cover account
currency, actual broker symbol aliases and different contract sizes for all three
instruments, direction-specific evidence, high win rate with negative expectancy,
required uncertainty/independent periods, default and empirical-only A policies, DEMO
account restriction, price tick grids, minimum stops, entry timing, quote/spread field
consistency, failed commits, restart/idempotency, append-only triggers, schema mismatch,
audit tampering, credential exclusions and safe CLI errors.

## Real versus mocked integrations

Real local NumPy/statistical calculations, Pydantic normalization, SQLite transactions,
filesystem artifacts and installed package imports were executed. The full regression
also exercised existing real local backtesting.py, pandas, ta, DuckDB and Parquet code.
Assurance reuses the actual earlier-stage contracts/rules/evidence helpers.

All broker snapshots, market contexts, economic feeds, historical outcomes and operator
approvals in the new tests are mocked/synthetic. No such record was installed into the
operator registry or production evidence. The original 16 Windows MT5 integration
tests remain opt-in and were skipped on this host. Actual Windows setup, broker data,
infrastructure behavior and hosted GitHub Actions were not tested or claimed passed.

## Security and safety findings

- No broker mutation API, account login/switching, service deployment or external
  messaging is introduced. The engine performs calculations against supplied DTOs.
- Default account/server references and spread approvals are absent. The six supplied
  strategies remain DRAFT with no authorizations. LIVE stays disabled.
- Every report retains `executable=false`; assurance cannot replace portfolio risk,
  independent account reconciliation, sizing or final execution checks.
- Research output cannot be discovered/promoted automatically. CLI configuration and
  reviewed evidence must be outside the configured research output root, including
  symlinks. Operator configuration ownership and host ACLs remain essential.
- Existing broker login/server exclusions survive request normalization and audit
  serialization. CLI errors omit raw exception/input contents; secret-exclusion tests
  passed. No actual broker credentials were used or exposed.
- Audit hashes detect inconsistency, not a privileged attacker rewriting all inputs,
  approvals and hashes. Source authenticity and genuine preregistration need independent
  operator review. No model or arbitrary indicator weighting creates probabilities.

## Limitations and outstanding prerequisites

No actual strategy profitability or calibrated probability is established. Real
point-in-time history, independently reviewed preregistration, broker specifications,
fees, sessions and economic/news coverage are still required. Earlier evidence with
an old implementation hash or absent development context is not grandfathered into
approval; explicitly regenerate/review it. Missing data remains unavailable.

Current cost stress supports the verified USD linear-contract assumptions of the
existing research harness. It is conservative empirical R estimation, not tick-level
fill reconstruction or account-currency conversion. Liquidity uses spread/tick-volume
proxies. Block bootstrap only captures dependence at its configured scale; Wilson
intervals assume binomial sampling. Neither protects against unknown future shifts
or proves a trade's outcome. External predictive models remain untrusted claims until
a separate leakage-controlled calibration/model implementation is justified by data.

No continuous worker, full portfolio engine, position sizing, broker execution or
realistic continuously operating paper broker is implemented by this stage. The
offline CLI consumes files; it does not independently establish a live broker read.
Freshness timestamps must originate from the trusted deterministic data producer.
Real Windows timing and broker acceptance remain unverified.

## Before Stage 5

Review the new assurance inputs, conservative policy and persisted report contract.
Perform the separately configured Windows read-only verification, validate actual
symbol/session/contract/cost data and assemble genuine reviewed strategy evidence.
The future Portfolio Risk Engine must independently verify an unexpired journal report
against expected mode, signal/version, policy and current broker identity, then reconcile
account-wide positions/orders/exposure and retain final rejection authority. It must
never infer position size or order permission from an assurance grade. No Stage 5
implementation was started.
