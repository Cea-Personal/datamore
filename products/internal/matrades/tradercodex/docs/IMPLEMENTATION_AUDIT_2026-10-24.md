# Codex Trading implementation audit — 24 October 2026

Follow-up: [implemented repairs and remaining acceptance](IMPLEMENTATION_REPAIRS_2026-10-24.md).
The original findings and defect probes below describe the source before those repairs.

## Verdict

The repository contains substantial tested infrastructure, but the requested autonomous
trading workflow is not complete. The remaining work includes reproducible code defects,
research/data integrations that are missing, and Windows operating acceptance that has
not been established. More green component tests alone will not close these gaps.

Keep EURUSD, XAUUSD and BTCUSD. Codex owns strategy development and validation. No strategy
needs to be supplied by the operator. Continue preserving capital controls, exact-version
approval, PAPER/DEMO separation and the LIVE prohibition.

This audit changes no production Python, execution configuration, account settings,
strategy authorizations or risk locks. It creates this report and offline reproduction
artifacts, and corrects readiness notes in AGENTS.md and README.md. It does not provide
a new Windows patch or require another installation.

## Evidence and limits

- Current offline baseline: **983 passed; 21 external integration cases deselected**.
- Ruff lint and format checks passed; strict mypy passed for **106 source files**.
- **11 separate synthetic reproduction cases confirmed the defects they exercise.**
  These cases intentionally assert current faulty behavior: their passing is evidence
  of a defect, not evidence of a successful fix or a profitable strategy.
- Reproduction harness: `research/output/implementation-audit-2026-10-24/test_reproductions.py`.
  It uses existing synthetic fixtures, blocks network access, and never creates a native
  MT5 transport or sends Telegram messages. The main test suite is unchanged.
- Source/dependency implementation digest:
  `752ff149a04aa2f6560b0eb4f103ef4140322a87dd62a5ac7b030a153ca72a85`.
- Runtime evidence is the operator's **22 October 20:00 UTC** diagnostic. It is not a
  current observation of the Windows server on 24 October.
- The local registry has six DRAFT versions, zero validation references and zero
  authorizations: **18 strategy/instrument research cases**, none actually validated.
- No real broker Parquet history is present in this development checkout. No private
  trading read tool is connected to this chat. Existing Windows data may be present
  on the server; its absence here does not mean it is absent there.
- No new Windows, RDP, reboot, demo-order, protective-order or network-failure acceptance
  test was performed. This audit does not establish profitability or exhaustive correctness.

## Confirmed execution and data defects

### A01 — P1: research brackets and runtime tick-grid checks disagree

**Code:** `strategies/rules.py:251`, `strategies/verification.py:250`,
`assurance/execution.py:144` (paths relative to `src/codex_trading/`).

Rules generate stops/targets from floating ATR values. Historical verification rounds
them to the broker tick grid; the production candidate retains the unrounded values and
assurance rejects them. The reproduction changes only the synthetic ATR from 2 to 2.013:
the rule produces a candidate, then execution checks return
`protective_price_off_broker_tick_grid`.

**Fix:** one explicit instrument-specific bracket-normalization contract shared by
research and runtime, bound to the broker specification. Recompute risk/reward after
normalization, bind the resulting geometry to assurance, and retain rejection of invalid
or unapproved geometry. Do not merely remove the tick-grid check.

**Acceptance:** non-round ATR values for all three contract specifications produce the
same protective prices in replay and runtime, or the same documented rejection.

### A02 — P1: historical work blocks the trading loop and can consume the entry deadline

**Code:** `execution/worker.py:305`, `execution/worker.py:521`,
`mt5/history.py:217`, `intelligence/data.py:46`, `assurance/engine.py:138`.

Every scan synchronously synchronizes and reads five timeframes per symbol, then moves
to the next symbol. `HistoryStore.manifests()` reads and verifies every Parquet chunk
before the requested-window filter runs. Synchronization calls it twice. A synthetic
three-chunk cache required **10 Parquet reads to consume one recent two-candle window**.
The October 22 diagnostic also showed broker/account/quote observations aging past their
validity during scanning.

The entry policy permits only five seconds after confirmation. A reproduction adding
two seconds per timeframe causes the otherwise eligible synthetic setup to be rejected
as `next_open_entry_confirmation_too_old`. This is an operability defect, not a reason
to pretend an old signal is fresh.

**Fix:** move backfill, gap repair and bulk verification outside the execution-critical
path. Keep a bounded validated analysis window, index metadata by requested interval and
generation, and verify selected content without repeatedly loading unrelated history.
Maintain protective management and fresh account/quote reads independently. Give each
symbol a bounded scan budget and persist failed/incomplete scans accurately.

**Acceptance:** all three symbols meet a measured entry-latency budget with a realistic
archive; slow history never blocks position protection. Corrupt selected data still fail
closed. Do not add a second uncontrolled MT5 execution worker.

### A03 — P1: one position's data failure can starve management of other instruments

**Code:** `execution/worker.py:222`, `execution/worker.py:457`,
`execution/management.py:124`, `execution/paper.py:24`.

The management loop does not isolate individual position failures. A stale EURUSD quote
raises before the following BTCUSD position is visited; this is reproduced. Account/risk
collection also occurs before management, and PAPER account valuation requests every
open virtual position's quote. An unavailable market or inconsistent book can therefore
prevent management of an otherwise manageable position on another market.

**Fix:** separate the new-entry suspension decision from existing-position protection.
Verify account/ownership, isolate per-position failures, retain broker protective orders,
and let unaffected instruments receive management turns. Unknown prices must not be
invented or used to value/close a position.

**Acceptance:** stale/closed EURUSD plus fresh BTCUSD suspends new entries as appropriate
while BTCUSD still receives its predefined protective/time-exit management.

### A04 — P1: management discards actual broker fill price and volume

**Code:** `execution/management.py:150`.

Management retains only `transport.send(action).status`. It calculates realized P&L and
remaining volume from the requested price/volume. The reproduction returns a different
fill price and half the requested volume under a FILLED response: the local record still
becomes CLOSED for the entire requested amount. The deliberately inconsistent response
should have required reconciliation, not been accepted. A normal full-volume fill at a
different price would also be accounted at the wrong price.

**Fix:** persist the full management request/result; independently reconcile actual
deals, volume, fees, price, remaining position and protective levels. Validate inconsistent
responses and explicitly handle partial closes. Commit local outcomes atomically.

**Acceptance:** slippage, partial fills, contradictory responses and restart between
submission/result persistence cannot falsely mark a position closed or invent P&L.

### A05 — P1: ambiguous management attempts have no reconciliation resolver

**Code:** `execution/management.py:131`, `execution/engine.py:232`.

SUBMITTING/UNKNOWN management attempts block future actions for that signal. Entry
reconciliation updates order/position records but does not resolve the
`management_attempts` journal. The reproduction supplies a known, unblocked position due
for a time exit, with an earlier UNKNOWN attempt: management never proceeds. Code search
finds no other resolver for this table.

**Fix:** reconcile each management intent against broker orders/deals/positions and
record a proven outcome. Retain lockout when the outcome cannot be established. A restart
must resume reconciliation; it must never delete the attempt or blindly resend it.

**Acceptance:** timed-out partial close and stop modification recover correctly when
broker evidence is sufficient, and remain suspended when it is insufficient.

### A06 — P1: intraday grid traversal fails across DST even during confirmed closure

**Code:** `mt5/timebase.py:16`, `mt5/timebase.py:57`, `mt5/quality.py:145`.

Rejecting ambiguous raw broker timestamps is appropriate. The same wall-clock decoder is
also used to step through expected candle boundaries. At a skipped/repeated hour this
raises before the quality checker can account for a verified closure. Reproductions for
both 2026 seasonal transitions use **no rows and a verified closed Sunday**; H1 validation
still raises DATA_QUALITY.

This matters for the configured Europe/Helsinki interpretation around **25 October
2026**. It does not independently confirm the broker's actual DST rules. Existing tests
cover daily 23/25-hour candles and ambiguous raw times, but miss this intraday traversal.

**Fix:** distinguish raw-time ambiguity from UTC-aware expected-grid traversal, honoring
verified broker session evidence. Preserve UNKNOWN for genuinely ambiguous source rows.

**Acceptance:** H1/M15/M5 over closed spring/autumn Sundays validate correctly; ambiguous
open-market BTC source times remain unavailable unless independently resolvable.

### A07 — P1: research protocol date is incorrectly tied to the historical market date

**Code:** `strategies/models.py:190`.

`declared_at > development.start` is rejected. A protocol honestly declared on October
24 cannot test a chronological 2025 development / 2026 holdout dataset. The reproduction
passes only after falsely moving the declaration into 2024. **Do not backdate it.**

**Fix:** separate market sample dates, protocol registration, data access and actual
experiment execution. Freeze the protocol before running/inspecting the holdout, preserve
chronological nonoverlap and record prior exposure to the data. Historical research and
a genuinely prospective forward trial must be distinguishable.

**Acceptance:** an honestly registered historical experiment is allowed; future data,
overlapping samples, altered protocols and tuning against a holdout are rejected or
explicitly classified as exploratory rather than validation evidence.

### A08 — P1: refreshing an interval loses its earlier catalog generation

**Code:** `mt5/history.py:164`, `intelligence/data.py:49`.

The catalog primary conflict is interval start/end; an update replaces its payload.
The old Parquet file can remain on disk, but its receipt/policy manifest is no longer
queryable. The reproduction reads a series at time T, refreshes the identical interval
at T+1 minute, then the same read at T returns None. This breaks point-in-time replay
and auditability of repaired/revised history.

**Fix:** retain immutable receipt/policy generations and query the latest eligible
generation at the requested cutoff. Distinguish acquisition coverage from versions of
evidence. Preserve original source receipts and content hashes during repair.

**Acceptance:** repairing history never changes what an earlier as-of read can see;
repeated synchronization remains incremental, and selected corrupt content fails closed.

## Missing research and operating integrations

### A09 — P1 capability gap: no completed strategy-development/validation run

**Evidence:** `config/strategies.json`, `strategies/cli.py:55`,
`ai/workflows.py:205`, `config/research-workflows.json`.

Six hypotheses exist, all DRAFT. The verifier handles one exact version/instrument at a
time. The weekly workflow produces a read-only baseline; it does not generate hypotheses
or execute a research batch itself. The five schedule declarations are disabled, and
their presence does not establish an installed scheduler or a running Codex research task.

**Fix:** use the existing rules and verifier in an auditable 18-case research workflow.
Codex prepares hypotheses/protocols, tests fixed rules with actual data, records failed
experiments and produces reviewable evidence. Keep outcomes separate by instrument,
session, regime and direction; measure opportunity frequency and days with no signal.
No automatic activation, parameter mining of holdouts or daily-trade quota.

**Acceptance:** each case has real reproducible results or a specific missing-input
status. Qualified versions reach one concrete operator review before PAPER activation.
If none passes, report that result honestly instead of manufacturing an approval.

### A10 — P1 capability gap: monitoring bridge is not a historical research intake

**Code:** `ai/models.py:43`, `ai/adapter.py:121`, `execution/worker.py:72`,
`strategies/cli.py:105`, `strategies/verification.py:46`,
`calendar/fundamental.py:36`, `news.py:547`.

The bridge exposes bounded, expiring current snapshots (read limits up to 500 items;
the worker's default analysis window is 300 elapsed intervals). It has no paginated
historical Parquet export/import contract. Connecting it alone will not deliver the
multi-period dataset needed by the verifier.

Historical verification also consumes one supplied fundamental bundle. A current export
does not establish past news/calendar availability. News storage has an as-of bundle
query, but it is not wired as a per-cutoff historical source into the verifier; calendar
projection uses CURRENT snapshots, not retrospective HISTORY imports. Backfills must
not be relabeled as observations available before their actual receipt.

**Fix:** add a separate controlled immutable research intake with bounded archive export,
manifests/hashes, broker-specific specifications/cost evidence, historical session
evidence and as-of source records. The current monitoring snapshot remains read-only
and unsuitable for executable prices. Use historical source resolution at each replay
cutoff; clearly label reconstructed or unavailable evidence.

**Acceptance:** reproduce one dataset and experiment offline from its archive and hashes;
deny credentials, runtime configuration writes and order methods. Later news revisions
cannot enter earlier signals. A missing bridge/archive produces a clear blocked status.

### A11 — P1 input-lifecycle gap: current schedules/costs cannot support ongoing entries

**Code:** `operations/paper_setup.py:163`, `assurance/execution.py:150`,
`mt5/sessions.py:107`, `execution/worker.py:311`.

The supplied profile verifies sessions only from October 20 to November 1, while D1/H4/H1
requests extend earlier. Its total validity is about **298.39 hours**, shorter even than
the default 300-interval H1 lookback. Waiting cannot fit that entire H1 window into this
profile. The initializer writes **verified=false** planning costs with 24-hour validity
starting at the October 20 observation; there is no normal ongoing cost-refresh pipeline.
These are deliberate safe observation defaults, not trading-ready cost evidence.

Continuous sync now appends acquired intervals without retrying incomplete chunks. That
prevents repeated full downloads but leaves no automatic bounded repair queue for a real
gap. The user should not be required to locate individual candles manually.

**Fix:** maintain dated, sourced current/historical session policies and renewable
broker observations, separating verified fee terms from planning assumptions. Add bounded
gap-specific broker rechecks outside the hot path and classify no-tick intervals versus
verified closure versus missing data. Never manufacture candles, change a validity date
without evidence, or mark planning costs verified just to enable entries.

**Acceptance:** real history/cost inputs cover the selected research windows and current
execution period; expire safely when renewal fails. Midnight gaps are either repaired
from broker data or remain explicitly unresolved. Contract sizing remains instrument-specific.

### A12 — P1 data-access gap: employment coverage and historical calendar remain unavailable

**Evidence:** October 22 diagnostic: BLS CPI/jobs HTTP_403, historical Forex Factory
HTTP_403 with FAILURE_LIMIT; current Forex Factory, Octa, Fed, ECB, rates, BEA and CoinDesk OK.
**Code:** `news.py:43`, `calendar/sync.py:56`, `intelligence/fundamental.py:34`.

The gap is source-specific, not evidence that all feeds failed or that there are no
events. There is no automatic reviewed alternative for the blocked required employment
category. A working news endpoint also does not prove exhaustive geopolitical coverage
or a directional forecast; the current engine primarily checks source/category coverage
and event windows alongside deterministic technical analysis.

**Fix:** integrate an accessible permitted source or controlled timestamped ingestion
for each required missing category and historical calendar. Record source suitability,
publication/receipt times, coverage and revisions. Respect access denials, pacing and
failure limits; do not bypass publisher controls or substitute successful current polls
for historical coverage.

**Acceptance:** separately test current calendar, historical calendar, employment,
macro and crypto news. Missing or stale required evidence still blocks affected setups.

### A13 — P1 integration gap: normal PAPER startup cannot enable setup notifications

**Code:** `operations/paper_start.py:32`, `operations/paper_start.py:89`,
`operations/supervisor.py:41`, `execution/worker.py:390`, `operations/telegram.py:69`.

The prepared PAPER launcher has no notification opt-in and calls the supervisor with
its default `notifications=False`. The reproduction confirms this. The generic supervisor
supports notifications, but it does not by itself supply the prepared stack's source
process and environment overlay.

Candidate alerts are queued before assurance/portfolio risk. Messages contain only
event type, instrument and time, with no strategy, direction, entry, protection or reason.
They therefore do not provide the requested concise alert for a fully qualified setup.

**Fix:** one explicit operator-controlled notification setting carried through the
prepared launcher; queue a sanitized structured qualifying-setup event after mandatory
gates. Include strategy/version, direction, entry zone, stop/target, expiry and evidence
reference. Retain critical operational/exit alerts and suppress routine diagnostic noise.
Do not block protection on Telegram delivery or claim delivery when only queued.

**Acceptance:** mocked Telegram tests cover the real launcher path, approval/rejection,
deduplication, redaction and delivery failure. Actual delivery remains an operator opt-in.

### A14 — P1 recovery gap: the public-source process is started but not supervised

**Code:** `operations/paper_start.py:66`, `operations/paper_start.py:89`,
`operations/supervisor.py:63`.

The parent starts the source process, suppresses its stdout/stderr, then blocks inside
the trading-worker supervisor. It waits for the source child only during shutdown.
A source-process crash has no bounded restart or direct process-health signal on this
normal route. Expiring feed records eventually fail closed, but collection does not
recover autonomously.

**Fix:** supervise both existing processes with independent health, bounded restart
budgets and persistent sanitized failure reasons. Preserve existing source cooldowns,
single-collector locks and failure counters through restarts.

**Acceptance:** an immediate collector crash and a later crash both become visible and
recover within budget; exhausted recovery suspends affected entries without a restart storm.

### A15 — P1 deployment gap: registered startup does not launch the prepared PAPER stack

**Code:** `scripts/windows/Register-TradingTask.ps1:12` and `:16`.

The registered task hard-codes root `config/worker.json` and launches the generic
supervisor. The working prepared configuration is selected through
`config/paper-setup.windows.json`; it also supplies a session/anchor overlay and source
collector. The task bypasses that route. With shipped unbound defaults it cannot start
the prepared account worker.

The logon task intentionally starts only after secure user logon. This does not establish
automatic recovery immediately after a Windows reboot before anyone signs in. Do not
solve that distinction by adding insecure automatic login or assuming Session 0 can
control the desktop terminal.

**Fix:** register the same reviewed entry point used interactively, with explicit prepared
configuration, state root, environment, sources and notification choice. Define the
secure post-reboot operating procedure and verify the actual interactive session.

**Acceptance:** task and foreground launches select the same account/configuration;
duplicate workers are refused. Record real RDP disconnect, reboot/logon, terminal restart
and network-interruption outcomes separately from unit tests.

### A16 — P2 consistency gap: optional management/PAPER assumptions differ from research

**Code:** `strategies/verification.py:180`, `execution/management.py:71`,
`execution/management.py:163`, `execution/paper.py:46`, `execution/engine.py:87`.

Research partial exits use closed bars/next-open assumptions; runtime partial exits use
the live quote threshold without requiring that closed-bar confirmation. PAPER realized
costs use the reserved conservative cost allowance rather than a separately itemized
execution-cost ledger; paper margin level is not recomputed when shadow margin changes.
These outputs must not be presented as verified realized broker execution performance.

The native transport can serialize pending order types, but the normal engine rejects
every entry trigger except MARKET_NEXT_OPEN and constructs market requests. End-to-end
approved pending-entry strategies are not implemented. These are capability/consistency
limits, not a reason to improvise new entry/exit rules.

**Fix:** share explicit management/execution assumptions across replay and runtime,
separate risk allowances from simulated realized costs, and either implement approved
pending-entry contracts end to end or clearly scope the initial runtime to market orders.

**Acceptance:** the same fixed trade tape produces explainable matching partial/time
exit behavior and correctly reconciled cost/margin accounting in PAPER and research.

## Additional release/acceptance observations

- Many substantive stage files are still untracked in this checkout. Review and include
  all intended source/tests/configuration templates in a reproducible commit/release;
  do not commit credentials or indiscriminately add the separate Matrades export.
- The GitHub workflow already declares Linux and Windows offline jobs plus PowerShell
  syntax checking. This audit did **not** execute those GitHub jobs or native PowerShell.
- Some stage documents describe their original implementation boundary and are historical.
  Earlier statements that implementation/stage completion meant an operating autonomous
  trader were too broad. Update completion claims against the acceptance results below.
- Backup metadata explicitly says cross-database atomicity is false. A verified collection
  of individually valid files is not proof of cross-journal/Parquet recovery consistency;
  perform actual quiesced backup/restore and reconciliation acceptance.
- Existing safe constraints remain valuable: independent DEMO account verification, hard
  LIVE rejection, persistent signal/order state, no blind entry resubmission, broker
  exposure reconciliation and stale-input rejection. Preserve these while repairing defects.

## Repair sequence and completion criteria

1. **Execution correctness:** A01–A06. Add conventional regression tests asserting the
   corrected behavior; the reproduction harness deliberately asserts the faults and must
   not be mistaken for that acceptance suite. Establish per-symbol management isolation,
   correct fills, unknown-action reconciliation, DST handling and measured scan deadlines.
2. **Automated data readiness:** A08, A10–A12. Implement immutable bulk research intake,
   historical/as-of source resolution, dated session evidence, renewable verified costs
   and bounded gap repair. Present one short status report rather than asking the
   operator to inspect every candle or edit many files.
3. **Actual strategy development:** A07, A09, A16. Correct the research protocol semantics,
   then run the six fixed hypotheses across all three instruments on real broker data.
   Record data/cost assumptions, chronological holdouts, uncertainty, expectancy,
   drawdown and opportunity frequency. Reject inadequate results; no minimum daily quota.
4. **One operating path:** A13–A15. Wire meaningful opt-in alerts, both process watchdogs
   and the prepared Windows startup path. Deliver one reviewed consolidated release.
   Preserve the existing installation and runtime data.
5. **Acceptance before progression:** obtain actual PAPER fills and lifecycle evidence
   for reviewed versions; then separately authorize and observe DEMO orders/protection,
   restart, unknown-result recovery and backup restoration. LIVE remains disabled.

Completion means the entire approved path works with real inputs and recorded operating
evidence. It does not mean every hypothesis passes or that a trade is guaranteed each day.
