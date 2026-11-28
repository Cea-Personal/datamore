# Stage 3 — Multi-strategy research

Stage 3 consumes Stage 2 `MarketOutlook` observations and Stage 1 verified Parquet
history. It has no terminal connection, order API, activation command or scheduler.
All six shipped versions in `config/strategies.json` are DRAFT. The operator's
production configuration remains empty. DEMO and LIVE execution remain disabled.

## Contracts and registry

`src/codex_trading/strategies/models.py` defines immutable validated contracts for
versioned specifications, operator authorizations, research plans, broker cost
assumptions, candidates, trade outcomes, performance and validation reports.
`registry.py` loads one explicit manifest, rejects duplicate versions and rejects a
runtime manifest in a `research` directory. The CLI also checks the configured
research output root, resolving symlinks. No research directory is scanned for
activation or evidence.

States are DRAFT, BACKTESTED, VALIDATED, PAPER, DEMO, APPROVED_LIVE, SUSPENDED and
RETIRED. These are recorded governance states, not automatic transitions. Every
post-draft active state requires evidence references. SUSPENDED, RETIRED and
APPROVED_LIVE cannot produce candidates. LIVE authorizations are rejected.

Each specification records instruments, regimes, permitted analytical sessions,
parameters, required conditions, confirmations, entry, stop, target, trailing,
invalidation, maximum holding bars, setup expiration and optional partial exits.
The implementation in `rules.py` defines the executable predicates; prose fields
document those predicates and do not create new executable behavior. Rule changes
require a new version and verification. Code and dependency hashes bind evidence
to the implementation, including the market intelligence layer.

An authorization binds exact strategy ID/version, specification hash, instrument,
mode, evidence hash, operator reference and approval/expiration times. Runtime
selection requires PAPER state plus PAPER authorization, or DEMO state plus DEMO
authorization. Neither path grants permission to execute. Backtests never edit the
manifest. Production approval remains an explicit operator file review outside
research output, protected by host filesystem permissions.

## Deterministic setup rules

All predicates use closed M15 observations with synchronized, available D1/H4/H1/M5
context. Missing indicators needed by a family mean no setup. Missing or conflicting
fundamentals, uncovered calendar risk, stale/future context and unknown regimes
block selection. The intelligence policy hash must match. Replay context is only
accepted in explicitly requested research scans.

Trend families require D1/H4 direction agreement and H1 without an opposing
direction. Other families require the same directional agreement or D1/H4 both
RANGING. A latest opposing M15 BOS/CHoCH invalidates the proposed direction.
Stage 2's generic continuation-scenario requirement is replaced by each family's
exact predicate; genuine data-quality/event restrictions remain mandatory.

| Family | Exact additional confirmation |
|---|---|
| Trend pullback | Directional rejection or engulfing; low touches EMA20 and closes above it for longs (inverse for shorts); EMA20 above EMA50 for longs; RSI 40–70 long or 30–60 short. |
| Key-level rejection | Directional rejection/engulfing; candle intersects an already-confirmed active H1/H4/D1 support/demand/range-low zone for longs (resistance/supply/range-high for shorts); closes beyond the held edge; midpoint distance within configured ATR bound. Nearest level then ID determines ties. |
| Liquidity sweep and structure shift | M15 sweep followed strictly later by same-direction BOS/CHoCH on the current close, within the configured lookback; directional candle body. Recorded sweep-bar extremes are required. Stop lies beyond current and sweep-bar extremes plus ATR buffer. Inferred liquidity is not verified institutional orders. |
| BOS and retest | Previously confirmed same-direction M15 BOS/CHoCH within lookback; later candle intersects its price and closes on the held side, with directional rejection/engulfing and bounded ATR distance. |
| Breakout continuation | Prior-range close breakout plus same-direction displacement and minimum relative tick volume, as objectively defined by Stage 2. |
| Mean reversion | D1/H4 both RANGING; long RSI <=30 and candle low below lower Bollinger band with close back above; inverse short RSI >=70; directional rejection/engulfing. |

Defaults use London and New York analytical sessions. IANA time zones handle DST;
manifest session order breaks overlapping-session ties. These do not establish
broker opening hours. Actual executable session/quote checks belong to assurance
and execution, which remain disabled.

Entry is the M15 bid close reference with an ATR-bounded range. Every family uses
MARKET_NEXT_OPEN in the research harness. Default stop is beyond the confirmation
candle extreme, additionally beyond the rejected level or recorded sweep extreme
where applicable, plus 0.2 ATR. Target is 2R by default. Parameters are explicit in
the manifest. No pending-entry model is claimed. Setup expiration is the earlier
of the outlook validity and configured elapsed M15-bar lifetime. Maximum holding
uses available M15 bar count. Optional partial exit triggers on a closed price at
configured R; it fills next open and must preserve minimum volumes and increments.
Optional ATR trailing tightens only after a closed candle. Confirmed opposite
structure or unavailable/conflicting context schedules a next-open research exit.
Stops/targets and chronological-partition boundaries also terminate positions.

These are research hypotheses, not evidence that familiar approaches are profitable.
Correlated indicators do not count as independent profitability evidence.

## Selection and evidence gates

`StrategySelector.select()` defaults to approval enforcement. It rejects missing,
expired, altered, unverified or version/instrument-mismatched evidence. Criteria
are recomputed from outcomes and the stored equity curve; a claimed `passed` flag
alone is insufficient. A content hash detects accidental modification, not a
malicious writer capable of replacing both evidence and approval files.

Development, out-of-sample and each optional subsequent walk-forward holdout are
chronological and nonoverlapping. Acceptance criteria must be recorded before the
development period starts; the date field alone cannot prove genuine preregistration.
Preserve the external operator research record. No parameter search or strategy
ranking uses holdout returns. Walk-forward runs fixed rules, without refitting or
optimizing on previous holdouts. It is optional when history is insufficient.

Each required sample must meet the configured minimum (schema floor 20; example
30). Every holdout must have positive net expectancy, established profit factor
at least the declared threshold and acceptable mark-to-market drawdown. Development
also needs the minimum sample. These thresholds screen evidence; they are not
statistical proof or a guarantee of profitability. No-loss samples have undefined
profit factor and fail closed. Synthetic history cannot qualify.

For the current candidate, the predeclared joint session/regime group must pass
sample, expectancy, profit-factor and realized-drawdown criteria in **each** holdout.
ATR/price, ADX and relative volume must fall inside the development-only envelope.
No small profitable subgroups are searched or selected. More rigorous uncertainty,
conditional modeling and assurance are later-stage work.

If multiple versions/families propose the same directional exposure, all are rejected
for explicit future portfolio review. Opposing directions are also all rejected.
Signal IDs bind instrument, exact specification/version, direction and confirmation
time, so repeated analysis within the same closed bar retains the same ID.

Candidates contain entry range, stop/target, R/R, evidence, market report/hash
references, signal/expiration times and validation state. `executable` is always
false. An explicit `--research` scan can inspect draft patterns and labels every
result `research_only=true`; it cannot provide an execution authorization.

## Historical execution assumptions

`verification.py` uses the installed, locked `backtesting.py` `FractionalBacktest`.
It does not implement another broker adapter. Each invocation evaluates exactly
one strategy/version/instrument and fixed broker lots. Lot quantum equals contract
size times broker volume step, supporting fractional underlying quantities.
Different instruments need separate broker cost/specification files.
Broker point and tick size are separate inputs. Initial brackets round outward to
the verified tick grid, and off-grid historical OHLC disqualifies evidence.

Historical bid OHLC is converted to a midpoint envelope using the worst recorded
spread in that window, floored by the explicit fallback spread. This conservative
cost envelope may use the whole window; it never enters signal predicates or
strategy selection. It is an execution assumption, not historical ask/tick replay.
Long brackets refer to bid and short brackets to ask; midpoint bracket conversion
and half-spread fees on both sides preserve that distinction under the envelope.

Commissions support per-side notional basis points and account-currency per-lot
fees. Slippage basis points are an extra fee approximation; they do not reconstruct
stop execution paths. Swaps use signed account-currency per-lot daily rates,
broker-specified rollover weekdays/hour/time zone and triple day. Rates must be
verified for the relevant historical period. Weekday indices are Monday=0.
The initial verifier supports USD account and quote currency only; other account
currencies fail instead of inventing conversion rates.

Fees affect library cash/margin accounting. Swaps are applied at actual rollovers
to the mark-to-market curve, including partial exits, with additional margin checks.
Overall drawdown includes unrealized equity; subgroup drawdown is explicitly
realized-only. Partial fills of a position's exits are grouped as one trade, preventing
win-rate inflation. Observed win rate is never a predicted probability. Variable
timeout/partial outcomes contribute their actual net P&L and net R.

Both stop and target touched within one OHLC candle uses the library's pessimistic
stop-first assumption **and disqualifies the report as approval evidence**. Entry
gaps outside the permitted range remain in outcomes and also disqualify evidence.
Expired entries, unfilled/unclosed submissions, library warnings, incomplete runs,
missing coverage, insufficient samples, unknown costs and implementation changes
block eligibility. No losing trades are silently removed. Brackets through price
gaps remain approximations. Finite liquidity, variable historical contract/margin
terms and live execution must be independently verified before forward trading.

## Commands

From the repository root, install the existing development/research extras:

```powershell
uv sync --locked --extra dev --extra research
.\.venv\Scripts\python.exe -m codex_trading.strategies.cli --help
```

macOS/Linux equivalents use `.venv/bin/python`. The installed entry point is
`codex-strategies`; `python -m` also works without relying on PATH activation.

Scan an actual Stage 2 JSON report. Assign `$OutlookPath` to its existing `report.json`
and `$AsOfUtc` to the timestamp being evaluated; do not substitute an old report for
current market data. This command intentionally enables draft **research** inspection:

```powershell
.\.venv\Scripts\python.exe -m codex_trading.strategies.cli scan `
  --outlook $OutlookPath --as-of $AsOfUtc --research
```

Omit `--research` for enforced exact-version approval/evidence selection. Supply each
reviewed, operator-owned evidence file explicitly with `--evidence`; research output
is rejected as runtime evidence. The default registry ships with no authorizations,
so normal selection produces rejections.

For verification, copy and replace **every** field in
`config/strategy-costs.example.json` using the selected instrument's actual broker
specifications and historical fee evidence. It is synthetic and `verified=false`.
`config/strategy-plan.example.json` contains future illustrative dates, not an actual
plan or validation result. Record a real plan and criteria before evaluating history.
Do not claim the example was preregistered. Keep instrument-specific inputs in research.

Set `$HistoryRoot` to the existing Stage 1 MT5 history directory, `$AccountRef` to its
hashed account reference, and the other path/date variables to your actual validated
inputs. `$FundamentalsPath` is a Stage 2 `FundamentalBundle` JSON with historical
source receipt times and coverage, not a current news download relabeled as historical.

```powershell
.\.venv\Scripts\python.exe -m codex_trading.strategies.cli verify `
  --strategy-id trend-pullback --version 1.0.0 --symbol EURUSD `
  --history-root $HistoryRoot --account-ref $AccountRef `
  --fundamentals $FundamentalsPath --costs $CostsPath --plan $PlanPath `
  --created-at $CollectionTimeUtc --expires-at $EvidenceExpiryUtc
```

Repeat with each of the six actual manifest IDs and instrument-specific inputs.
Missing historical news/coverage remains unavailable and may yield no qualifying
trades; never fabricate historical event coverage to make a backtest pass.
Replay recomputes point-in-time analysis and can be slow over long archives; there
is no optimization platform or distributed research infrastructure.

## Artifacts and verification

By default, commands write `research/output/strategies/<content-hash>/report.json`
and `report.md`, plus `research/output/strategies/audit.sqlite`. Output must stay
inside `Settings.research_root`. The SQLite index stores append-only manifest
snapshots and results. JSON has complete outcomes, overall/session/regime metrics,
cost assumptions, chronological partitions, data/code hashes and limitations.
Files are created through an atomic directory rename; repeated identical results
are idempotent and conflicting manifest reuse is rejected. Operational foundation
journal schemas are untouched.

Exit 0 means an artifact was produced, including rejected/no-evidence results.
Check `reliable`, `passed`, `data_quality_issues`, each window's `issues`, sample
counts and net metrics in the JSON. Hashes/reference text do not authenticate an
upstream provider. Host ACLs must protect operator manifests and reviewed evidence.
Research and production must not share write permissions in eventual deployment.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/strategies -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
```

Tests are synthetic and offline, using the real backtesting library and local
SQLite/Parquet libraries. The original 16 opt-in Windows MT5 tests remain separate.
No strategy is approved by these correctness tests. Stage 4 has not begun.
