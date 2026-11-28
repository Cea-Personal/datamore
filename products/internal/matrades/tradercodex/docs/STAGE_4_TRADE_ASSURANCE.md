# Stage 4 — Trade Assurance Engine

`codex_trading.assurance.engine.TradeAssuranceEngine` independently assesses Stage 3
candidates before portfolio risk review. It consumes existing Stage 1 broker DTOs,
Stage 2 closed-candle context and sourced fundamentals, and exact-version Stage 3
validation records. It does not connect to MT5, place orders, size positions, change
strategy approvals or modify risk limits. All execution adapters remain disabled.

The original `components/assurance.py` and `DecisionService` are preserved foundation
scaffolding. Their hypothetical `PAPER_ACCEPTED` status is not a fill or a Stage 4
assurance result. Subsequent portfolio/execution integration must use the new typed
`TradeAssurance` protocol and persisted `AssuranceReport`. No production worker is
introduced here.

## Inputs and authority

`AssuranceRequest` contains a non-executable `TradeCandidate`, its original bound
`MarketOutlook`, a current `FundamentalBundle`, and `ExecutionInputs`. The latter reuse
`BrokerQuote`, `TradingSpecification`, `ConnectionHealth`, `AccountSnapshot` and
`VerifiedSchedule`; current verified costs additionally bind the account/server hashes,
actual broker symbol and their observation/expiration times. No second MT5 adapter
is created. The caller must supply snapshots from the trusted Stage 1 producer.
A saved JSON timestamp is not independent proof that a real broker was contacted.

The operator-owned registry and evidence are explicit inputs. A normal assessment
requires the exact version, parameter hash, instrument, PAPER/DEMO state, authorization,
mode, evidence hash and approval validity. Research candidates, drafts and absent
approvals cannot proceed to portfolio risk. LIVE, suspended and retired strategies
are rejected. DEMO risk review additionally requires a fresh demo account snapshot;
this does not enable DEMO execution. No tool or command changes approval state.

The default `config/assurance.json` has null expected account/server references and no
spread limits. It therefore fails closed. Populate only reviewed hashes and limits
from actual Stage 1 observations. Do not put logins, passwords, tokens or server
credentials in this file or request documents. Keep operator configuration/evidence
outside research output with filesystem ACLs that research tools cannot rewrite.

## Layer 1 — Strategy evidence

The engine retrieves the exact referenced validation record, validates its digest and
current implementation/dependency hash, and recomputes performance from the recorded
outcomes/equity. It checks reliable/passing status, data-quality issues, verified
transaction costs, sample size, chronological holdouts, age/expiry, profit factor,
drawdown and payoff. Every required holdout must pass; a strong period cannot conceal
a failing period. Current code changes invalidate older implementation hashes.

Default assurance thresholds are stricter than the Stage 3 example plan:

| Requirement | Default |
|---|---:|
| Development trades and each OOS/forward holdout's trades | At least 50 |
| Independent held-out periods | At least 2 |
| Joint session/regime/direction trades in each holdout | At least 50 |
| Profit factor | At least 1.2 |
| Average payoff ratio | At least 0.5 |
| Maximum equity drawdown | At most 10% |
| Validation report age and latest holdout age | At most 90 days |

These are configurable evidence screening criteria, not profitability promises or
universal statistical sufficiency. Chronological separation, provenance, independent
review and data authenticity remain necessary. A strategy name, `passed=true` flag
or operator reference alone cannot satisfy these checks. Synthetic records cannot
qualify as actual validation evidence.

## Layer 2 — Setup validity

The engine reruns the exact Stage 3 family predicate on timestamp-valid closed candles.
It compares the complete recomputed candidate with the input, including geometry,
trigger, session, regime, key-level references, source hashes and expiry. Replacing
measured evidence with AI commentary or editing entry/stop/target does not qualify.
Mixed instrument observations, conflicting higher-timeframe direction/regime, missing
frames, replay context and insufficient technical confirmation block risk review.

An unexpired research setup is not sufficient for a next-open market entry. The
default execution confirmation delay is under five seconds; a quote must be recorded
at or after confirmation. A later unchanged price does not silently revive an old
next-open trigger. The separate longer research setup expiration remains useful for
monitoring, not permission for delayed execution.

Current economic/event coverage is recomputed from the supplied fundamental bundle,
independently of the old outlook's readiness flag. All instrument-specific required
categories must be covered and facts confirmed, timestamp-valid and unconflicted.
The configured analysis event guard cannot be weaker than assurance's default
30-minute guard. Missing calendar/source data means no risk review, never no risk.

## Layer 3 — Conditional evidence

The fixed joint session/regime/direction group is evaluated in every held-out period;
no search for attractive small subgroups or alternative parameter values occurs.
Volatility (ATR/price), trend strength (ADX) and relative tick volume must lie within
the development-only envelope. Current price distance to the referenced level and
the actual spread must also lie within development support. Current event coverage
must match the validated event state and guard.

Stage 3 now records optional `ValidationContext` in its evidence: development spread
ceiling, level-distance bounds and the event-guard definition. It derives these from
development data and fixed strategy rules. Older records without this context are
insufficient; no retrospective assumptions are invented to grandfather them.
Both selector and assurance separate direction in the fixed evidence group.

Spread and relative tick volume are liquidity proxies. They do not establish market
depth, institutional order placement or guaranteed execution capacity. Unsupported
conditions return MONITOR; incomplete evidence can at most support PAPER_ONLY.

## Expected value and statistical uncertainty

Expected net return is expressed in initial-stop-risk units, R, using the observed
outcome distribution in the fixed conditional group. Partial exits, break-even
outcomes, timeouts and other holding-period returns retain their actual net R;
they are not forced into a win/lose payoff formula.

For each outcome, current verified contract/lot assumptions, side-specific bid/ask,
spread, commissions, slippage and rollover costs stress its gross R. The engine caps
positive returns at the current approved target, reduces them for adverse entry
movement/risk-distance changes, and never improves observed net R just because a
current cost estimate is lower. It then averages the resulting variable returns.
Missing or invalid execution inputs leave current expected value unavailable.
Nonpositive expected value is rejected even when historical win rate is high.
These are conservative empirical stress estimates, not calibrated price forecasts.

The expected-value interval uses a reproducible moving-block bootstrap, stratified
by chronological holdout. Blocks never cross holdout boundaries. Defaults: five
consecutive conditional outcomes per block, at least ten effective blocks, 1,000
replications, fixed seed and 95% interval. Memory use is batched. By default the lower
bound must be positive. Too few blocks or an interval spanning zero cannot approve.
Dependence beyond the chosen block scale, nonstationarity, selection history and
future regime shifts are not resolved by this interval.

Historical net-positive frequency and a descriptive Wilson interval are reported
separately. The Wilson interval assumes binomial sampling and is not used as a
calibrated current-trade probability. Historical win rate is not the probability of
reaching the target first.

## Probability estimation

No adequate actual training/calibration/test dataset or approved calibrated model is
present in this repository. This implementation therefore returns
`PROBABILITY_NOT_ESTABLISHED` with a null conditional probability on every report.
It does not add scikit-learn or train a model on synthetic fixtures.

Optional `ProbabilityModelClaim` input is explicitly untrusted audit material. Both
uncalibrated claims and claims that merely say `calibrated=true` are rejected as
probability evidence. An LLM percentage cannot become a prediction through this field.

A future model requires a separately reviewed implementation with an exact outcome
definition, chronological train/calibration/validation/test separation, independent
calibration evaluation, uncertainty/OOD checks and immutable artifact/version binding.
Target-before-stop-before-holding-limit labels must distinguish timeouts and partial
paths from profitable net outcomes; ambiguous OHLC paths cannot provide fabricated
binary labels. No such predictive capability is claimed here.

## Ratings and decisions

| Rating | Meaning |
|---|---|
| A | All mandatory gates and explicit higher evidence thresholds pass. Default policy also requires a validated probability model, so A is unavailable in the default implementation. |
| B | All mandatory gates pass with adequate positive empirical evidence and uncertainty under the approved policy. No winning probability is implied. |
| C | Critical current inputs/setup are usable, but approval or statistical/conditional evidence is insufficient; PAPER_ONLY. |
| BLOCKED | A mandatory current-data/setup/condition gate fails, or the opportunity is rejected. |

Default A thresholds additionally require at least 200 conditional outcomes and three
independent holdouts. An explicitly reviewed empirical-only policy may disable the A
probability requirement; it must still satisfy every other mandatory threshold.
Changing a policy produces a different audit hash. There is no command-line rating
override or strategy-side mechanism to alter these thresholds.

Decisions are APPROVE_FOR_RISK_REVIEW, REJECT, MONITOR and PAPER_ONLY. Rejection covers
disabled modes/versions, expired/altered candidates, corrupt evidence, nonpositive EV
and component errors. MONITOR covers unavailable current inputs and OOD conditions.
PAPER_ONLY never grants execution or bypasses a later portfolio gate.

## Persistence and reports

Every valid typed assessment is committed to `var/assurance.sqlite3` before it is
returned. SQLite uses WAL, FULL synchronous commits, an application/schema identifier,
append-only triggers and a transaction. The journal preserves the request, exact
manifest, exact-version evidence records considered, both policies, input/report hashes,
source timestamps, data-quality findings, layer results and final report.
Broker login/server secrets excluded by the Stage 1 schemas remain excluded.

Identical requests/policies/evidence at the same evaluation timestamp are idempotent.
Later assessments of the same signal create additional records. Reads verify envelope,
input and report integrity. Hashes do not defend against an attacker who can rewrite
all data/configuration; host ACLs and independent reviewed source archives remain
necessary. Unknown or unrelated database schemas fail closed. An unsuccessful commit
raises and no successful assessment is returned. Malformed schema input raises before
evaluation; raw malformed payloads are not logged or persisted as valid trade decisions.

The CLI additionally writes content-addressed `report.json` and `report.md` under
`var/assurance-reports/`. The journal is authoritative if report export fails after
commit. Every report carries signal, source, evidence, policy and implementation
references; current entry/zone, stop/targets/RR; observed evidence; expected return and
uncertainty; probability status; reasons, validity and rating. `executable` is always
false.

## Commands and integration

From the repository root, use the existing CPython 3.12 environment:

```powershell
uv sync --locked --extra dev --extra research
.\.venv\Scripts\python.exe -m codex_trading.assurance.cli --help
```

Set `$RequestPath` to an actual validated `AssuranceRequest` JSON produced from the
existing components, `$EvidencePath` to an explicitly reviewed validation record,
and `$AsOfUtc` to the aware UTC evaluation time. The files must contain actual sourced
snapshots; the example configuration and synthetic tests supply no current prices.

```powershell
.\.venv\Scripts\python.exe -m codex_trading.assurance.cli `
  --request $RequestPath --evidence $EvidencePath --as-of $AsOfUtc --mode PAPER
```

The registered equivalent is `codex-assurance`. macOS/Linux uses `.venv/bin/python`.
Paths can be changed explicitly with `--registry`, `--policy`, `--intelligence-policy`,
`--journal` and `--report-root`. Registry, assurance policy and evidence cannot be
loaded from the configured research-output root, including through symlinks. Reviewed
evidence must be copied through an operator process, never discovered automatically.
The CLI only reads supplied files; it does not obtain a broker quote itself.

Exit 0 means a result was durably assessed/exported, including rejection. It does not
mean an opportunity or trade was approved. Exit 2 is a redacted command/configuration,
storage or input failure. For offline replay/testing, timestamps must describe that
replay explicitly and the result must never be treated as a current execution permit.
An outlook marked `replay=true` cannot pass setup validation.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/assurance -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
```

The subsequent Portfolio Risk Engine must independently load/verify a persisted,
unexpired report and match its mode, signal, strategy version, policy and fresh broker
identity/state. It retains final rejection authority, account reconciliation and sizing.
It must not trust an AI-supplied decision string or replace its own hard limits with an
assurance grade. No portfolio-risk implementation or execution worker is added in Stage 4.

Broker symbol restrictions follow the official
[MetaTrader symbol properties](https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants):
trade directions, market/protective-order support, tick size and stop/freeze distances
are independently checked. These checks are not an `order_check` call or a guarantee
of an eventual fill. No real Windows infrastructure or broker acceptance test was
executed during this stage.
