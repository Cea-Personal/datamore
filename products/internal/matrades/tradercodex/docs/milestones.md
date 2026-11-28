# Milestones and acceptance criteria

## Forex Factory supplement to Stage 8

The six implementation steps are typed calendar contracts, adaptation of the
exported parser/tests, immutable SQLite storage and resumable backfills, opt-in
collection/diagnostics, point-in-time intelligence integration, and acceptance
preparation. Local automated verification is recorded in
`FOREX_FACTORY_COMPLETION_REPORT.md`. Real provider/Hetzner acceptance is separate
and must pass before operator activation. This supplement does not begin Stage 9.

Each milestone needs a completion report covering implementation, changed files, tests,
real/mocked integrations, security/safety, limitations and next-stage prerequisites.
Stop after the requested milestone; none of the later stages is automatically authorized.

The operator's current numbering is authoritative: **Stage 1 is the read-only MT5
adapter**. The earlier foundation was also called Stage 1 in its historical report.
That report is preserved as a record; the sections below clarify the current boundary.

## Completed foundation

Acceptance criteria:

- Installable CPython 3.12 project, lockfile, canonical AGENTS.md, safe dotenv example,
  explicit modes and strict typed schemas.
- All requested components have separate typed ports; real local persistence, provenance
  archive, structured logs and a mandatory two-gate offline decision path work.
- Empty strategy registry and spread policy, kill switch on by default, LIVE rejected,
  MT5/Telegram disabled and no external connection during tests or CLI commands.
- Automated critical tests, lint/format/type checks pass locally; GitHub Actions has
  Ubuntu/Windows CPython 3.12 jobs. Actual hosted execution requires a repository push.
- Architecture, operational requirements, research separation and next-stage criteria
  are documented. No market performance or profitability is asserted.

## Operator Stage 1 — Read-only MT5

Implementation is complete locally with mocked MT5 and real local storage. Actual broker
verification requires explicit Windows configuration and opt-in tests.

Acceptance criteria:

- Official MT5 read-only adapter on Windows; verified identity/account type, no order path.
- Broker symbol mapping for EURUSD/XAUUSD/BTCUSD; UTC quote/bar normalization, contract,
  lot/step/tick details, sessions, time zones/DST, holidays and freshness/gap tests.
- Incremental/resumable Parquet capture with source and file hashes, transactional
  checkpoints, explicit COMPLETE/INCOMPLETE/UNKNOWN metadata and bounded request sizes.
- Normalized account balance/equity/margin/currency, all positions, pending orders and
  historical orders/deals. Terminal health, identity changes, transient recovery,
  failed requests, stale data and corrupted storage are tested.
- Account, positions and pending orders reconcile completely, with explicit unavailable
  states. Connection faults and stale data produce NO_TRADE. Windows integration tests
  report observed results separately; mock tests are labeled. No order APIs are exposed.
- Document the SDK session-calendar limitation; unknown sessions cannot produce an
  executable foundation quote. Use verified broker calendars/anchors for completeness.
- Windows instructions and all read-only commands are supplied. No service deployment,
  execution, strategy activation or Stage 2 work occurs.

## Completed operator Stage 2 — Market intelligence

Closed-candle synchronized analysis, timestamped fundamental source contracts, objective
structure/levels/inferred liquidity, technical features, regimes and JSON/Markdown/SVG
outlooks are implemented. Missing inputs remain unavailable. See the Stage 2 completion
report for executed synthetic checks and external integration limitations.

## Completed operator Stage 3 — Multi-strategy research

Acceptance criteria:

- Six deterministic, versioned families have exact triggers and protective/management
  policies; registry defaults to DRAFT with no authorizations.
- Normal selection enforces instrument/regime/session, exact approval/evidence/version,
  validity, data quality, development envelopes and joint session/regime holdout evidence.
- Missing evidence, negative expectancy, duplicates, conflicts, expired setups and
  unapproved versions are rejected. Candidates cannot authorize execution.
- Real backtesting.py runs use instrument-specific lot quanta, bid/ask cost envelopes,
  commissions, swaps, slippage, fixed chronological partitions and optional walk-forward
  windows. Intrabar ambiguity and incomplete runs fail evidence eligibility.
- Research JSON/Markdown outcomes, evidence hashes and append-only SQLite manifest/result
  snapshots are reproducible. No automatic optimization, approval or activation occurs.
- Critical synthetic tests and the full earlier-stage regression suite pass. Actual
  Windows MT5 and broker strategy results are reported separately from mock tests.

## Operator Stage 4 — Trade assurance (implemented)

Acceptance criteria:

- Exact-version historical evidence, after-cost performance, payoff, drawdown, sample,
  freshness, holdout stability and data integrity are independently verified.
- Setup rules are recomputed from confirmed point-in-time observations. Missing calendar,
  conflicting context, expired triggers and AI commentary cannot authorize risk review.
- Fixed session/regime/direction evidence and development-only volatility, ADX, volume,
  level-distance, spread and event support prevent unsupported conditional selection.
- Variable partial/timeout outcomes and realistic current costs determine conservative
  expected net R; nonpositive EV is rejected and required uncertainty is explicit.
- No arbitrary probabilities or unverified model claims. Probability remains unestablished
  without separately validated calibration evidence; default A rating is unavailable.
- Fresh Stage 1 quotes, account identity/currency, broker constraints, session schedules,
  permissions and stop/target/RR/price limits are checked without connecting or ordering.
- All results persist before return; audit integrity, append-only operation and failure
  cases are tested. No successful result bypasses subsequent portfolio risk.

## Operator Stage 5 — Portfolio risk (implemented)

Broker-confirmed exposure, current-equity sizing, cashflow-adjusted peak, risk tiers,
concentration/correlation/stress/margin limits and atomic durable reservations. See the
Stage 5 completion report. Unexplained or stale broker state means no new trade.

## Operator Stage 6 — Continuous PAPER/guarded DEMO (implemented)

Three-instrument candle-close worker, mandatory assurance/risk gates, persistent order
states, ambiguous-result reconciliation, deterministic protection and account worker leases.
LIVE is unavailable. Actual DEMO fills/brackets/recovery require separate Windows acceptance.

## Operator Stage 7 — Windows operations (implemented; infrastructure acceptance pending)

Repeatable scripts, interactive-session supervision, process locks, health, redacted alerts,
backups and recovery. PowerShell syntax and local fault simulations pass. Hetzner deployment,
RDP/reboot/network/terminal and real notification tests remain unrun; no autologon is configured.

## Operator Stage 8 — Controlled Codex intelligence (implemented; activation pending)

Five skills, signed one-way projections, 13 authenticated read-only tools with permissions,
rate limits and audit; structured reports/charts and five disabled IANA-zone schedules.
Remote transfer and real scheduled Codex runs require operator setup. Research cannot activate
strategies or alter execution/risk. Stop here: Stage 9 is not authorized.

## Later roadmap — Separate LIVE authorization review

LIVE remains disabled. Moving toward live requires explicit operator authorization,
documented validation and a separately reviewed implementation. AI agents cannot enable
it, increase risk limits or submit unrestricted live orders. Define initial capital and
strict size/exposure limits, independent monitoring, stop/rollback criteria and operator
control before any live implementation is considered. No guaranteed return or win rate.
