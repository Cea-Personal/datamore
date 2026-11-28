> Current implementation: Stages 1–8. The foundation contracts below remain compatible,
> while `portfolio/`, `execution/`, `operations/` and `ai/` implement the later stages.
> Historical references to missing sizing/execution apply to the legacy `components/`
> and `runtime.py` scaffold. The continuous worker uses the Stage 4–6 contracts described below.

# Architecture

## Optional economic-calendar supplement

`calendar/models.py`, `parser.py`, `store.py`, `sync.py`, `collector.py` and `cli.py`
adapt the supplied Forex Factory reference export into an independent Python
collector. `calendar/fundamental.py` implements the existing `FundamentalSource`
boundary using only stored, integrity-checked observations. The trading worker
never performs calendar HTTP requests. Collection is explicitly enabled by operator
configuration and a network flag; no reference export, research directory or
strategy file is automatically discovered.

SQLite stores immutable decoded response bodies, normalized snapshots, hashes,
source coverage, timing uncertainty, original/import receipt times and request
audit. New generations record changed schedules; verified historical coverage is
reused across restarts. Shared OS-user pacing, cooldowns and process locks remain
separate from account execution locks. Calendar facts carry interval blackouts for
DAY/UNKNOWN timing and never claim broader news coverage. The existing assurance
and risk gates retain final authority. See [operation and acceptance](FOREX_FACTORY_INTEGRATION.md).

Codex Trading is a single Python package and, in later stages, a single supervised
deterministic process on Windows. Components are modules and typed protocols, not
network services. SQLite stores operational decisions; Parquet stores historical
datasets; in-process DuckDB reads verified Parquet. No database server or message broker
is needed. Matrades has no role or dependency.

## Responsibility and trust boundaries

Codex performs offline research, proposes changes, runs tests and produces reports.
Production code must run from approved configuration without Codex, an LLM API or an AI
framework. No model may change risk policy or activate a strategy through a runtime tool.
Research output is not runtime input. Approved configuration is operator-maintained in
`config/production.toml`; there is no promotion endpoint or automatic directory scan.
Loading a production file from the configured research directory, including through a
symlink, is rejected. This is application-level separation; host ACLs are still required
to prevent an account with write privileges from replacing production files.

```mermaid
flowchart TD
    Sources[Timestamped data sources] --> Data[Market data and verified archive]
    Data --> Analyses[Fundamental / technical / structure / regime]
    Manifest[Operator-approved strategy manifest] --> Scanner[Setup scanner]
    Analyses --> Scanner
    Scanner --> Assurance[Trade Assurance Engine]
    Assurance --> Risk[Portfolio Risk Engine]
    Account[Complete account / positions / pending exposure] --> Risk
    Risk --> Journal[Durable decision journal]
    Journal --> Paper[Paper decision acceptance]
    Journal -. later validated stage .-> Demo[Verified demo MT5 execution]
    Demo -. later validated stage .-> Positions[Position reconciliation and protection]
    Positions -.-> Risk
    Research[Codex offline research] --> Proposal[Validation reports / proposals]
    Proposal --> Operator[Explicit operator review]
    Operator --> Manifest
```

Dashed paths are future work. This stage provides neither a trading loop nor fills.
Both gates are called on every valid decision request, including a denied request, so
the journal contains both results. Gate errors become NO_TRADE with a generic reason;
raw exceptions are not journaled. Invalid boundary objects raise before evaluation and
cannot produce acceptance. Journal-write failure propagates and prevents a successful
return. Once present, a signal UUID is consumed: retries with identical inputs/configuration
return its original decision, and reuse with changed inputs is rejected. Reevaluation
requires a new signal UUID and is not an automatic retry of the old candidate.

## Components and current implementation

All ports live under `src/codex_trading/components/` and can be tested independently
using injected implementations. Constructor/import paths never start integrations.

| Component | Interface/module | Current implementation |
|---|---|---|
| Market data | `MarketDataProvider`, `DatasetReference`, `mt5/` | Read-only MT5 quotes/bars/ticks/specifications, quality checks and resumable Parquet; offline archive/DuckDB reads |
| Fundamental analysis | `FundamentalAnalyzer`, `intelligence/fundamental.py` | Timestamped fact/coverage ingestion, revisions, conflicts and missing-risk handling |
| Technical analysis | `TechnicalAnalyzer`, `intelligence/technical.py` | Causal EMA/ADX/RSI/MACD/ATR/Bollinger/pattern/participation features |
| Market structure/liquidity | `intelligence/structure.py` | Confirmed pivots, BOS/CHoCH, levels/sweeps/gaps and objective zone lifecycles |
| Regime classification | `intelligence/engine.py` | Configurable deterministic regimes and synchronized closed-candle analysis |
| Strategy registry | `StrategyRegistry`, `StrategyDefinition` | Read-only registry from validated manifest; empty by default |
| Research/validation | `StrategyResearcher`, `ValidationReport`, `CostAssumptions` | Typed evidence/cost contracts; backtesting.py installed and smoke-tested only |
| Setup scanning | `SetupScanner`, `Strategy` | Ports only; no approved setup algorithms |
| Trade assurance | `TradeAssuranceEngine` | Approval/version/symbol, expiry, provenance freshness, four analysis readiness checks, spread policy |
| Portfolio risk | `PortfolioRiskEngine` | Complete exposure, fresh portfolio/estimate, currency/quote/signal binding, monetary limits and margin |
| MT5 execution | `ExecutionGateway`, `DisabledMT5Execution` | Disabled; demo evidence helper is structural only |
| Position management | `PositionManager`, `ProtectiveAction` | Planning port only; no position modifications |
| Trading journal | `TradingJournal`, `SQLiteJournal` | Real SQLite transactions, append-only triggers, input/config snapshots, idempotence |
| Operational monitoring | `HealthCheck`, `OperationalNotifier`, `mt5-health` | Actual terminal/broker/identity read health; Telegram disabled; safe structured logs |
| Codex workflows | `research/README.md` and research contracts | Controlled offline research/review workflow; no production promotion code |

`runtime.build_decision_service` explicitly composes the real gates and journal, storing
the non-secret configuration before any decision. Offline CLI commands do not call this
factory or load market data. Explicit `mt5-*` commands attach/read/shut down the local
terminal through the separate adapter. There is no trading loop or automatic wiring of
MT5 data into strategy decisions.

## Read-only MT5 boundary (operator Stage 1)

Stage 2 reads those verified historical generations through `intelligence/data.py`, then
produces typed outlooks and JSON/Markdown/SVG artifacts. It does not initialize MT5, change
production strategies or call the existing decision/execution service. See
[Stage 2 definitions](STAGE_2_MARKET_INTELLIGENCE.md) for exact timing and evidence rules.

`mt5/backend.py` is the sole native SDK boundary. It loads lazily on Windows AMD64 and
exposes a closed allowlist of read calls, lifecycle calls and Market Watch symbol selection.
There are no login/account-switching, order_check, order_send, order cancellation or
position modification operations. `DisabledMT5Execution` remains unconditionally disabled.
The existing terminal account may be DEMO, CONTEST or REAL for reads; this does not grant
execution permission or enable LIVE mode.

`mt5/adapter.py` owns one synchronous connection. Initialize uses only the explicit local
terminal path and bounded timeout, never login/password arguments. Expected account and
server are verified before and after reads, including retries. IPC/timeouts reconnect a
bounded number of times; authentication, invalid requests, no-history, mapping, identity
and data-quality errors fail without blind retries. SDK descriptions and exception text
are discarded. Health distinguishes reachable terminal transport from broker connection.

`mt5/schemas.py` defines finite Decimal prices/money, UTC event/collection times, explicit
nullable unavailable fields and broker/account/server references. Source login/server are
SecretStr values excluded from repr/serialization. Account references are SHA-256 over
server/login and server references over server; they are pseudonyms, not encryption.
Positions in every instrument are retained, with canonical symbol null when unmapped.
Discovery uses base/profit currency metadata, accepts XAU/GOLD and BTC/XBT aliases, rejects
ambiguity and verifies explicit overrides against current broker metadata. Canonical
classification on position/order/deal rows uses the adapter's verified mappings; records
remain intact even if discovery has not been requested.

`mt5/quality.py` rejects malformed/out-of-order/duplicate/off-grid OHLCV and future rows,
excludes forming or truncated bars, and reports leading/interior/trailing potential gaps.
The eight supported timeframes use SDK constants. SDK requests and normalized timestamps
are UTC, with half-open internal intervals. Zero reported real volume is retained; absence
is null. Quotes always require a new SDK read, valid bid/ask/spread and bounded tick age.
Historical storage is never a fallback for current prices.

The Python SDK has no `SymbolInfoSessionTrade` binding. `mt5/sessions.py` therefore uses
only explicit broker-verified schedules with IANA timezone, holiday overrides, validity
and symbol/server binding. Missing or expired calendars yield UNKNOWN. The diagnostic
quote exposes that state; `quote()` returns None unless availability is known OPEN and
freshness checks pass. Verified fixed UTC anchors allow complete bar-grid checks; DST
changes to broker grids need new validated anchors/intervals and never silent realignment.
No generic forex, gold or cryptocurrency trading hours are guessed.

`mt5/history.py` writes immutable Parquet generations and then commits per-series SQLite
coverage checkpoints. Normalized prices are decimal strings; nullable integer volumes are
preserved. The catalog records broker/account/server references, mapping, timeframe,
interval, collection time, completeness, gaps, validation-policy hash and payload hashes.
Readers verify files and normalized bounds before trusting coverage. Failed downloads or
writes do not advance checkpoints. Unchanged covered intervals are skipped; incomplete
chunks or changed validation policy are rechecked. UNKNOWN stays UNKNOWN when resumed.
Use one writer per series; there is no multi-process download scheduler.

## Financial and temporal contracts

Money/prices use finite Decimal values; malformed geometry, negative amounts, unsupported
symbols, missing provenance and naive times are rejected. All accepted timestamps are
normalized to UTC. The read-only session policy uses `zoneinfo.ZoneInfo` with tested DST
transitions/holiday overrides. Operators must verify broker-specific calendars and BTC
weekend hours; no session hours are assumed here.

Each observation has provider, dataset ID, record ID, event and receipt timestamps and a
SHA-256 reference. MT5 history hashes the canonical received SDK field/value rows and
preserves validated normalized candles, with a separate Parquet byte hash. It does not
retain native memory layouts or rejected payloads. A claimed provider/hash does not
authenticate the upstream source. Archive IDs are path-safe; Parquet generations are
never overwritten. Missing
manifests, content changes and row-count mismatches fail reads. Crash remnants remain
unreadable until explicitly investigated; hashes are not protection against an attacker
who can rewrite both data and manifest.

Every accepted candidate needs six strategy rules: entry, stop, target, exit, expiration
and invalidation. A strategy definition also binds version, supported symbols, validation
report hash and operator approval reference. Free-form legacy rule descriptions are
documentation contracts. Stage 3 adds deterministic family predicates and version-bound
verification in its separate registry; it does not activate the legacy runtime. An approval reference is not a digital
signature. The registry does not infer profitability from a familiar strategy name.

Risk estimates must include account-currency loss at stop, transaction costs, required
margin and provenance, bound to the exact signal UUID and quote hash. The current engine
checks estimates; it does not calculate lot size, contract values, conversions or margin.
It counts pending and open risk against total risk, includes estimated costs in the
candidate loss, and reserves candidate loss against daily-loss/drawdown headroom.
Per-trade/total limits reject amounts above the limit; daily/drawdown limits reject at or
above the limit. Stops do not guarantee fills or bound loss through gaps.

These baseline checks are not a complete production portfolio engine: correlated
exposures, pending-position counts, financing, cashflow-adjusted high-water marks,
gap/stress scenarios and atomic reservations remain future requirements. A single writer
is intended. The current service must not be used for parallel portfolio allocations;
it has no exposure reservation or account reconciliation loop.

## Modes and safety

| Mode | Foundation behavior | Future prerequisite |
|---|---|---|
| PAPER | Can journal hypothetical acceptance after both gates; never submits orders | Realistic cost/fill/position simulator before forward testing |
| DEMO | Configuration accepted, every decision denied for broker execution | Fresh MT5 account identity and `ACCOUNT_TRADE_MODE_DEMO` confirmation before each submission; complete validation |
| LIVE | Rejected by settings and decision service; no live adapter | Separate explicit operator authorization and documented validation; later reviewed implementation |

The official [MT5 account properties](https://www.mql5.com/en/docs/constants/environment_state/accountinformation)
distinguish demo, contest and real accounts. A future execution adapter must check the actual
`account_info().trade_mode` against the package constant, reject None/errors/contest/real,
verify the expected identity and permissions, and recheck after reconnects and immediately
before any order. A server name containing "Demo" is insufficient. The foundation helper
cannot establish those facts; even valid synthetic evidence cannot enable its disabled adapter.

No approved strategies are shipped, spread limits are unset, and DecisionService's kill
switch defaults to on. No unrestricted order gateway is shipped. Telegram failure must
not bypass gates; the eventual system requires independent local monitoring and protection.

## Storage and credentials

SQLite schema version 1 uses WAL, FULL synchronous commits, foreign keys, unique signal
IDs and append-only triggers for decisions/configurations. The full typed decision input,
both assessments, mode, UTC evaluation time and hashes are persisted. Configuration
snapshots exclude MT5 credentials, terminal path and Telegram secrets. New unknown schema
versions fail rather than silently migrating. There is no destructive migration tool.

Structured logging emits only known event enums and typed safe context fields. Raw log
messages, formatting arguments, unknown fields and exception details are suppressed.
SecretStr fields are excluded from repr/serialization. The CLI suppresses raw validation
errors. Application code must never log credentials, raw MT5 account responses, tokens,
dotenv contents or arbitrary research prose. Host operators can bypass SQLite triggers
or inspect process memory, so filesystem ACLs, backups and access control are necessary.

## Stage 3 strategy research boundary

`strategies/` implements six fixed rule families against synchronized Stage 2 observations.
`config/strategies.json` is an operator-owned, versioned DRAFT manifest with no activations.
Selection requires exact version/instrument/environment approval and evidence outside
research output; draft inspection requires an explicit research flag. Every candidate is
non-executable and still requires assurance and portfolio risk. Multiple compatible
signals are rejected for conflict or duplicate exposure rather than ranked by holdouts.

The offline verifier reuses Stage 1 Parquet and Stage 2 replay, preserving close and
source availability. It uses backtesting.py with broker-specific fixed lot quanta,
explicit costs and chronological development/OOS/optional walk-forward windows. Ambiguous,
incomplete, synthetic or insufficient evidence fails approval eligibility. It never
changes strategy state. Reports and manifest snapshots use a separate append-only
research SQLite index plus content-addressed JSON/Markdown files. The operational journal
and disabled execution boundaries are preserved. Stage 3 adds optional recorded event
candle extremes to the Stage 2 schema, so sweep stops use observed wick geometry.

See [Stage 3 definitions, assumptions and commands](STAGE_3_STRATEGY_ENGINE.md). No actual
broker strategy performance has been established. Portfolio risk, forward testing and
execution remain later-stage work; Stage 4 assurance is described below.

## Stage 4 assurance boundary

`assurance/` consumes Stage 3 non-executable candidates and exact validation evidence,
Stage 2 confirmed context/fundamentals, and existing Stage 1 broker DTOs. It independently
checks setup validity, evidence integrity, fixed conditional support, empirical expected
net R and fresh execution inputs. It does not create another MT5 adapter or connection.

`config/assurance.json` is an explicit operator policy, initially without broker identity
or spread approval. Ratings are documented evidence grades, not winning probabilities.
The current implementation has no approved calibrated prediction model and always
reports PROBABILITY_NOT_ESTABLISHED. Default A policy requires such evidence.

The full request, exact-version evidence considered, manifest, policies and resulting
Trade Assurance Report commit to a separate append-only SQLite journal before return.
Application/schema markers prevent confusing it with the foundation journal. Source,
input, policy, implementation and report hashes support reproducibility and later review.
Stage 3 adds development-only execution/level envelopes; older evidence is insufficient
until explicitly regenerated/reviewed. No state is promoted automatically.

APPROVE_FOR_RISK_REVIEW is the only positive assurance result. It retains `executable=false`
and grants no position allocation or broker execution. Future portfolio risk and execution
must independently verify the journal result, validity, mode, signal/version, approved
policy and fresh broker state. The old foundation `components/assurance.py` remains a
structural hypothetical-paper gate, not the Stage 4 production assurance contract.

See [Stage 4 policy and integration guide](STAGE_4_TRADE_ASSURANCE.md).


## Stages 5–8 operational boundary

The continuous pipeline is Stage 1 fresh broker/validated Parquet → Stage 2 confirmed
intelligence → Stage 3 exact-version operator-approved selection → persisted Stage 4
assurance → Stage 5 portfolio reservation → Stage 6 final checks/execution. Every link is
mandatory. An assurance result or AI report alone cannot reach the native mutation boundary.

`portfolio/` reconciles all broker positions/orders/deals, including manual exposure. SQLite
transactions serialize account-specific reservations. Current equity, broker profit/margin
calculation, configured costs, contract/lot constraints and conservative stress limits govern
sizing. Cashflows adjust the observed equity peak once per deal; unexplained balance movements
block progress pending complete history. Persistent locks and unknown exposure deny entries.

`execution/` records order intent before broker submission, never blindly repeats UNKNOWN
results, reconciles broker orders/deals/position identifiers and verifies protective orders.
PAPER positions are virtual; DEMO uses an independent native account-mode/identity check.
LIVE is not implemented. Existing market-next-open strategies cannot gain pending-entry
behavior from the transport's pending-order request builder. Management follows frozen
validated parameters and never widens a stop. Unknown/failed management suspends entries.

`operations/` uses per-account OS locks plus leases, an interactive-session supervisor,
structured rotating logs, expiring health observations, a durable redacted Telegram outbox,
SQLite online backups and verified immutable history copies. No public control endpoint,
Session 0 assumption or insecure autologon is introduced. Backup restore disables new entries.
Actual Windows/session/broker acceptance remains separate from local fault simulations.

`ai/` receives signed, expiring projections. The execution-side publisher selects normalized
read fields; the research-side stdio MCP opens no broker connection and has no mutation API.
Authentication, per-tool ACLs, strict inputs, bounded rates/output and committed read audits
restrict access. Files copied from Windows do not become fresh merely by being copied.
Research uses five skills and disabled timezone-aware schedule templates; reports/hypotheses
remain separate from runtime configuration and operator activation.

See the [risk guide](STAGE_5_PORTFOLIO_RISK.md), [execution guide](STAGE_6_EXECUTION.md),
[Windows runbook](WINDOWS_OPERATIONS_RUNBOOK.md) and [AI boundary](STAGE_8_CODEX_INTELLIGENCE.md).
