# V1 operational freeze

History import controls remain available under Research → Results & validation →
Backtest & paper → Historical data & imports; opening the page does not fetch them.
This profile is enabled by default through `MATRADES_V1_OPERATIONAL_FREEZE=true`.
Set it consistently for API, worker and agent-worker, and restart/redeploy those
services and the frontend together. It does not need a database migration.

## Short intraday research and independent validation

Settings → Research automation → Autonomous strategy validation now also saves design preferences even
when automatic progression is disabled. New research defaults to M15 strategy
candles and a 240-minute preferred holding duration, with ranking-only treatment.
H1 MT5 universe/context observations remain separate. Existing versions retain
their recorded timeframe; do not relabel an H1 version as M15 to speed up testing.

The duration preference never sends a clock-based close command. Backtests and
paper observation measure natural holding times, their median/90th percentile,
the fraction within the preferred duration and UTC-date-boundary overnight holds.
OHLC intrabar exits use conservative bar-end duration bounds. End-of-history
liquidations are censored rather than counted as naturally quick completed trades.
Selecting Require adds a qualification gate; ranking-only does not block a
profitable, otherwise eligible strategy solely on duration. Occasional long holds
remain possible without a forced exit.

Validation retains strict boolean promotion gates plus explanatory statuses:
PASSED, FAILED, WAITING_FOR_DATA and SKIPPED. Missing independent candles/trades
are not evidence of an unprofitable strategy. At least 60 completed post-selection
candles and the existing completed-trade/performance checks are still required.
The automatic continuation uses a pinned, bounded evidence window and attempt
budget; genuine sampled failures stop instead of extending until profitable.
Passing formal validation can start forward paper observation only with the
account's existing autonomous-validation authorization. Paper review, activation,
Trade Plans, risk checks and execution permissions remain separate gates.

For deployment, rebuild API, worker, scheduler, frontend and MT5 bridge together.
Recompile **bridges/mt5/MatradesMT5BridgeEA.mq5** in MetaEditor and attach that EA,
not one of the old copied files. The bridge publishes H1 context and additional
closed M15 history; deploy the backend before attaching the updated EA. Other
strategy timeframes require a source that actually provides that exact timeframe.
The authenticated bridge candle-history endpoint retains bars by exact account,
broker/server, symbol and timeframe. In the supplied Compose configuration its
SQLite history sits beside the command queue in the existing persistent
`mt5-command-data` volume. Preserve that volume across restarts. Historical coverage
accumulates from published bars; a requested 90-day lookback does not manufacture
90 days of data on first startup. Create new research to use the new M15 basis;
old immutable research/backtest archives are not rewritten. No central database
migration or live execution authorization is introduced by this change.

The fixed CFD universe is EUR/USD, XAU/USD and BTC/USD. Dynamic instrument
selection and its schedules are dormant; stocks, futures and additional instruments
are fenced from new entries and active strategy jobs. Nothing was deleted.

### History across market closures

The EA publishes valid last-session H1/M15 history even when quotes are old or closing
spreads are wide. These observations retain their original timestamps; publication does
not make them executable. Backend checks still reject stale open-market quotes/history,
invalid prices and excessive open-market spreads. During known broker closures, fresh
last-session evidence is preparation only and the scanner shows WAIT, without creating
an executable opportunity or authorizing entry.

Registry profiling first requests 100 candle intervals, then widens the calendar window
if fewer than 21 completed bars are returned (up to 14 days, or the initial window if
longer). This includes preclosure history just after reopening. It retains at most the
latest 100 completed bars, without substituting H1 for M15. Current selection still needs
a recent completed bar; older bars alone never authorize an opportunity after reopening.
Closed-session registry matching uses the recorded broker calendar's last close (with
the disclosed asset-class weekend fallback for legacy records) and is preparation only.
Insufficient and stale history errors now show the instrument, timeframe, completed-bar
count, latest timestamp and reference time. Missing metal-lane errors include published
symbols and recorded backend exclusions.

Deploy the updated API/worker/scheduler backend image, and recompile/attach
`bridges/mt5/MatradesMT5BridgeEA.mq5` (version 1.106). Preserve the bridge history volume.
No database migration or scanner-schedule change is needed. This cannot recover candles
that the terminal never downloaded or the EA never published; confirm successful history
publication before retrying a scan.

## Daily operation

1. In Settings, configure one active account, currency, balances, hard risk limits,
   verified MT5 primary bindings for Forex/Metals/Cryptocurrency CFDs, broker account
   mapping, and execution permissions. Leave new entries disabled until ready.
2. Set the scanner's time, timezone, weekdays and interval in Settings. No weekly or
   daily scanner cadence is hard-coded. Fixed membership does not expire; market,
   broker, setup and Trade Plan evidence still does.
3. Opening Today reads the selected account's existing evidence; it never starts a
   fixed-universe scan. Scans run on the UI-configured schedule or through the manual
   Scan fixed universe button. After the evidence loads, fresh MT5 account evidence
   skips synchronization; missing or stale evidence allows one automatic sync attempt
   per visit/account. Manual sync remains available for refresh/retry. Polling and
   domain events do not repeat the attempt, and background MT5 ingestion continues.
   A queued/running scan is reused, not duplicated. Schedules remain unchanged.
   Today shows the three instruments and current evidence. Missing/ambiguous broker
   mappings remain blocked. A qualified opportunity is not an instruction to trade.
4. A missing strategy creates an instrument/regime request in Research. Use Start
   automatic research for all eligible requests on the selected account, or Research
   this regime for one request. Both are explicit research authorization, not entry
   approval. Stale requests, suitable validated strategies and ongoing jobs are skipped;
   complete existing backtest/robustness/event-driven/forward-paper gates, review the
   proposal and explicitly activate the validated strategy. All seven families remain.
   Research also shows scan evidence for all three fixed instruments, even when an
   instrument has no eligible research request. Its scan status, regime (if measured),
   exclusion reason and available provider diagnostic explain why research cannot
   start. A newer unfinished scan is distinguished from previous completed evidence.
   Manual research contains only the AI-assisted development form. Shared latest-scan
   evidence appears once above the two research sections. Proposals, Backtest & paper
   and Research history are exclusive to Results & validation. Strategies is the sole
   strategy library and owns activation/suspension; validation controls remain in Research. Provider diagnostics are bounded and redact common credential
   representations. Older scans retain their original, possibly generic errors; run a
   new scheduled/manual scan after deploying the worker to collect detailed diagnostics.
5. From a fresh monitored setup on Today, build a risk-checked Trade Plan. Review its
   prices, lots/volume, stop risk, target scenarios, restrictions and freshness.
   Approve or reject with a reason. Approval binds the economic terms and expires
   with the plan. Equivalent decimal formatting does not change the terms.
   Legacy plans without broker-sized tickets must be rebuilt before review.
6. Approval rechecks the current setup and active/unchanged strategy, broker evidence,
   opportunity, hard risk, permissions and kill switches. Changed size/risk requires
   new approval; changed setup requires a fresh plan. No scan or AI call grants entry
   authority. Protective/exit commands and uncertain-outcome reconciliation are retained.
7. Trades is the broker/reconciliation monitor and home of the trade journal. Performance separates BACKTEST,
   PAPER and confirmed LIVE outcomes; active monitoring simulations are shadow
   evidence, not broker fills. Missing evidence is unavailable, not zero performance.

Overview is a read-only account-value, balance-change, equity-history and system-health
summary; balance change can include deposits/withdrawals and is not trading-only profit. Today
contains the operational actions: Sync MT5 account, Scan fixed universe, setup/Trade
Plan review and active-trade status. They no longer render the same workspace.

Account risk on Today is evaluated from fresh persisted broker and policy evidence
without requiring a Trade Plan. Aggregate open risk and remaining daily, drawdown
and portfolio capacity are visibility only: every potential trade still needs its
own authoritative sizing, risk checks and owner approval. Missing stops or limits
remain explicitly unavailable. Starting balance and balance entered during account
setup are labelled configured values, never substituted for live broker equity.
Stale snapshots are labelled last recorded; failed synchronization blocks execution
and risk authority until a successful poll restores evidence. Funnel counts reflect
recorded resources, not inferred
signals: valid setups count persisted Trade Plans; executed counts applied entry
commands, not acknowledgements. Owner reviews are audited with reasons. Existing
management/journal/performance records retain discretionary actions and broker facts.

## Workspace ownership

Connections and account bindings are managed only in Settings → Connections; old
`/connections` bookmarks redirect there. Research automation, including library discovery,
has its own Settings section rather than living under Accounts & risk. Scanner scheduling
remains separate and configurable. Knowledge → YouTube discovery owns video searches,
transcript ingestion and its schedule; provider credentials remain under Connections.

Research history is the canonical research archive. Old Extras research-folder bookmarks
redirect there while preserving any account filter. Extras retains code, bridge downloads
and advanced trade artifacts. Frozen instrument research is read-only, including its
historical-data tab, and shows saved schedules as dormant rather than upcoming jobs.
Operations contains dependency health and audit evidence, not another execution workspace.

Strategy performance links preserve account/version filters and keep evidence classes
separate. Hidden workspace panels retain unsaved drafts but stop background polling and
refetching when inactive. Knowledge Reindex uses the selected source’s retained chunks;
it cannot replace them with an import draft or discard transcript provenance.

## Background library maintenance and YouTube ideas

Settings → Research automation → Autonomous strategy validation now includes a separate, disabled-by-default
background library discovery policy. Enable autonomous validation first, then discovery,
and choose the local time, timezone, weekdays, daily research budget, concurrency limit,
same-active-strategy cooldown and qualified-library target. Celery Beat polls the saved schedule;
opening a page does not trigger discovery. Queued jobs survive broker delivery failures.

The worker researches coverage gaps, deteriorating recorded forward performance or newly
indexed YouTube knowledge, only for the account's current research instruments. This is
background work, not a dependency of live setup detection. The normal selector continues
to use existing eligible ACTIVE versions. Discovery does not activate a version, create
broker orders, change permissions or close positions. Failed candidates remain auditable.

Cooldown is checked against generated rules, parameters, instrument applicability and
timeframe, not the instrument's last research date. Only a qualified, healthy ACTIVE
version triggers it, measured from activation. Failed research/backtests, inactive or
suspended versions do not impose a cooldown. Different strategies for the same pair
remain eligible within the daily budget, concurrency and qualified-library limits.
Skipped duplicates and their cooldown expiry are recorded in holdout evidence.

New research reserves three chronological partitions before generating rules: development,
winner selection, and final independent historical validation. Generation cannot see the
selection or final-validation prices; selection cannot see final-validation results. A
cohort ledger prevents another research attempt from recycling the reserved validation
interval, including changing history providers. Only one winner advances from each cohort.
At least 120 completed bars are needed to partition history, with at least 60 unused bars
reserved for validation; those are evidence floors, not statistical proof. All existing
trade-count, robustness, transaction-cost, policy and execution gates still apply.

Formal validation of these new versions uses the reserved historical dates, including when
markets are closed. Missing provider history can retry within the pinned delivery budget;
a fully delivered but insufficient sample cannot expand into future candles or be tuned
until it passes. Old versions retain their original post-selection validation boundary and
are never relabelled as independently validated by this change.

Existing scheduled SerpAPI search → transcript ingestion supplies YouTube knowledge.
Research retrieves relevant transcript segments alongside other eligible knowledge,
uses supported ideas for strategy families and setup rules, and cites their reference IDs.
Cited provenance is retained on immutable versions and shown in the strategy library.
Transcripts are untrusted educational design ideas, not profitability evidence, economic
calendar coverage, broker prices, risk authority or approval. Undated sources have unknown
publication timing. No model-weight training or live web search was added to execution.

Optional evidence-based paper review stops new **paper** entries and reviews once all
existing gates pass, including at least 10 completed forward trades, positive after-cost
performance, complete data, and no open/pending positions. Otherwise the configured paper
observation window still applies. It never force-closes real positions or skips paper
evidence. Passing paper review produces an APPROVED version; live activation remains a
separate owner decision.

Deploy the updated API, worker, scheduler and web together. No database migration or MT5
EA recompile is required for this change. Configure/verify YouTube ingestion separately;
enabling library discovery does not create external-provider credentials.

## Notifications and Advanced

Telegram and in-app notifications remain available. Pushover queueing, sending and
channel tests are frozen even if old preferences/channels are still enabled. Existing
Pushover configuration and receipts remain stored. Attention notifications use the
existing durable outbox; repeated unchanged scans do not repeatedly notify. MT5
executed-entry notifications still require reconciled broker confirmation.

The seven normal pages are Overview, Today, Research, Strategies, Trades,
Performance and Settings. Agents, Knowledge, Operations/diagnostics, MT5 artifacts,
Extras and instrument-research history remain available under Settings / Advanced.
All 17 agent definitions, model choices and histories are retained. Knowledge
acquisition/retrieval/reranking is unchanged; no model training was added.

Research → Results & validation → Research history exposes the
existing archive directly. Choose strategy
research (including formal backtests) or historical market research; inspect recorded
rationale, hypothesis exclusions, PASS/FAIL gates, metrics, source evidence and full
diagnostics. Expand the original immutable output to compare it with the current
record. Failed runs without a manifest still show their retained errors. Only the
selected account is shown by default; include all accounts/unassigned history for
older records. Three newest records are shown first with Load more and status/search
filters. Legacy Extras research links redirect to this archive; viewing it does not restart research,
unfreeze instrument selection, approve strategies or authorize trades. Preliminary
eligibility is not formal validation. Forward paper evidence remains in Research →
Results & validation → Backtest & paper; absent evidence is not inferred.

Research has two sections: Strategy research and Results & validation. Manual
AI-assisted development is inside Strategy research, not a separate tab. The
automatic queue contains only pending requests identified in the latest scan,
at most one per EUR/USD, XAU/USD and BTC/USD. A newer queued, running or failed
scan does not resurrect requests from an older completed scan. Obsolete unstarted
requests are hidden, not turned into research history; stored audit records remain.
Requests are pinned to their scan. A fresh scan can offer a new explicit retry after
failed research; active jobs remain deduplicated across scans, and no retry is automatic.
Failed/degraded research outputs are available in Research history, not actionable
Proposals. Manual development requires your strategy idea and uses AI_ASSISTED
only; automated research uses AI_GENERATED through the research queue. Both feed
the existing proposal/version/backtest/paper pipeline. Missing verified historical
evidence blocks development with an explanation. Strategies links preserve the
account and version when opening validation. Live Trade Plans belong on Today;
Trades is read-only reconciliation. Legacy /trading and /configuration redirect to
/trades and /settings. Selecting a tab or test link does not invoke an agent/test.
Scanner schedules remain configurable in Settings; automatic research is a batch
start, not a new hard-coded recurring schedule. Autonomous validation still follows
the separate existing account policy and never grants live entry authority.

## Account synchronization through the existing bridge

The bridge is retained, not replaced: the EA still publishes signed account
snapshots to `/ingest`, market data to `/market-data/ingest`, and polls authorized
commands through the existing protocol. Matrades now polls its authenticated
`/snapshot` endpoint and persists observations through the existing reconciliation
logic. Duplicate polls do not create duplicate broker snapshots or refresh the EA's
observation time. Bridge/EA restarts are tracked without accepting old observations.

Configure an active MT5 connection with the shared credential and a verified
account-scoped binding (prefer BROKER_RECONCILIATION; otherwise an unambiguous
broker discovery/quote/terms binding). The EA's `InpMatradesAccountId` must match the
Matrades account ID, and the broker account currency must match the configured
currency. There is no fallback to another owner's/account's bridge.

With the Celery worker and beat scheduler running, account synchronization polls
every 10 seconds. This cadence is broker-account ingestion, not a research/scanner
schedule; existing UI schedules remain unchanged. Today → Sync MT5 account also
runs a one-shot read without waiting for beat. Account evidence older than 30
seconds or in the future is unavailable; the UI reports mapping, authentication,
network, currency and stale-publication errors without exposing credentials.
No poll places an order or changes execution permissions.

Roll out API, frontend, worker, beat and bridge together; retain existing database,
credentials and EA mappings. This account-sync follow-up needs no database migration
or EA recompilation. The terminal-version/publication checks below still apply if
the deployed EA is older or misconfigured. Live Hetzner connectivity has not been
verified by the local test suite.

## News coverage

For news coverage, configure the Forex Factory connection under Data sources and use
its manual scraper or saved account schedule. Both now attempt previous weeks for the
configured research lookback; strategy research/backtests request their actual candle
ranges too. Inspect `calendar_backfill` and `calendar_coverage.missing_dates` in the
retained research output when News is UNKNOWN. Provider access blocks stay explicit.

Historical HTML accepts positive `Day N` labels as date-only events, including
meetings lasting more than three days. A date in the time column (for example
`Aug 15th`) is retained with `time_precision: UNKNOWN`, its source label and row
date. For that event, `scheduled_at`/`scheduled_until` bound the page week's
conservative uncertainty window; they are not an inferred release time. Relevant
high-impact events with unresolved timing keep news UNKNOWN and block news-gated
entries inside that window. Low-impact unresolved rows do not invalidate the
entire week's coverage. Successful weeks are cached; malformed labels still fail
closed. Existing research archives remain immutable; rerun research after backfill
to obtain updated coverage evidence.
ECB requires configured SDMX series and verified account/lane REFERENCE bindings;
its citeable current macro channel does not replace a high-impact calendar. See
docs/research-stack.md for endpoints, historical template setup and timing limitations.
Deploy/restart API, worker and web for this follow-up; no migration or EA change.

## Research evidence and preliminary qualification

Hypothesis generation receives a discovery-only projection of the retained evidence.
Current scan prices/scores, current macro summaries, current account outcomes and
previous strategy performance are withheld. The scan regime is labelled a deployment
constraint, not an observation from discovery. Full evidence remains in the audit output.
Provider summaries retain first-seen availability; fetching historical observations
today does not make them eligible at an earlier backtest timestamp.

FRED requests an explicit observation range and vintage date; ECB requests only the
requested discovery range; CFTC bounds report dates and uses configured historical
week depth. FRED/ECB/CFTC complete snapshot batches are cached for the same owner,
account, instrument, connection configuration and range. Default cache lifetime is
3600 seconds (`MATRADES_RESEARCH_CONTEXT_CACHE_SECONDS`); archive integrity is verified
before reuse. This is historical context collection, not release-timestamp/vintage
reconstruction for every bar. ECB statistics and COT reports do not fill calendar gaps.

CFTC needs `configuration.contracts` with exact six-digit `code`, `report` (LEGACY,
TFF or DISAGGREGATED), 1–5 `categories` mapping category names to actual long/short
field pairs, optional `weeks` (2–1040), and optional explicit broker-symbol `aliases`.
Slash/no-slash spellings are equivalent; broker suffixes require an explicit alias.
Saving malformed supplied mappings fails validation. An unconfigured CFTC connection
can remain stored but cannot pass its health test. Tests probe each configured mapping
and category, not an unrelated row from the provider dataset; readiness is per instrument.
Configure verified account/lane REFERENCE bindings as before. No contract codes or
report fields are guessed automatically.

The versioned preliminary screen applies active account hard daily/drawdown limits
when present, labels incomplete-policy simulations, and requires a minimum trade
sample (default 10, `MATRADES_STRATEGY_RESEARCH_MINIMUM_SCREEN_TRADES`). A selected
proposal must support the target regime, meet that sample in the target regime, and
have positive target-regime expectancy after assumed costs. Other-regime eligible
CFD candidates remain approval-pending library proposals, never active strategies.
Fixed-family baselines carry explicit deterministic provenance and dependencies;
they no longer inherit the model prototype's indicators, sessions or event rules.

Results show target versus discovery regimes, global versus target eligibility,
failed simulation gates, cost assumptions and knowledge-retrieval exclusion counts.
Missing optional macro or knowledge context does not become synthetic evidence.
Incomplete news remains UNKNOWN; strategies needing calendar evidence remain blocked
by the existing evaluator. Formal unseen validation, robustness, forward paper,
activation and live Trade Plan permissions remain separate. Scanner schedules and
manual scan behavior have not changed. Deploy API, worker and web together and run
new research to obtain these diagnostics; old immutable outputs are not rewritten.

## MT5 rollout check — requires terminal access

Canonical source: `bridges/mt5/MatradesMT5BridgeEA.mq5`, version **1.104**. No EA
protocol redesign was made for this profile. Compare the deployed EA/version with
this source in the actual terminal; compile and attach that canonical file if needed.
This repository cannot establish the version running on your Hetzner terminal.

The EA currently defaults cryptocurrency discovery to zero. Enable BTC publication:
set `InpMaxResearchCryptoSymbols` to at least 1 and use the explicit research-symbol
inputs to publish only the broker's EURUSD, XAUUSD and BTCUSD listings (including any
actual broker suffix). Verify each lane's candles, bid/ask, contract terms and sessions.
Broker canonical currency metadata maps symbols; arbitrary suffix guessing is not
used. A missing or ambiguous executable MT5 listing is blocked, never replaced with
a research-only Coinbase/Twelve Data instrument.

## 8–12 week operating policy

Keep the profile enabled throughout the validation period. Change only P0 safety,
P1 broken core flow, P2 material data-quality defects, or P3 repeated observed user
friction. Record speculative ideas in the backlog. The flag has no automatic expiry.

Reactivation is deliberate: setting `MATRADES_V1_OPERATIONAL_FREEZE=false` restores
the retained broad-platform workflows and legacy autonomous-entry policy. This also
removes V1's owner-entry approval requirement; do not toggle it casually on a funded
account. Previously recorded artifacts and configurations are not removed by either
setting. Frozen jobs are retained for inspection, not silently replayed on reactivation.

Local tests use simulated broker/provider inputs and cannot certify live connectivity,
real fills, external notifications, terminal compilation or deployed EA identity.

## Codex credentials and research failures on Hetzner

The agent-worker now stores credentials in the persistent, writable `codex-state`
directory volume at `/root/.codex`. It no longer mounts the host's single
`auth.json` file read-only: Codex must be able to replace that file when refreshing
managed ChatGPT tokens. Host credentials are not deleted or automatically copied.
The new volume requires one sign-in inside the worker image, using file storage
rather than a host keyring. Keep the same Compose project name across these commands.

From the repository root on Hetzner, with your production environment file:

```bash
docker compose --env-file .env.production -f infra/compose/compose.yaml stop agent-worker
docker compose --env-file .env.production -f infra/compose/compose.yaml build agent-worker
docker compose --env-file .env.production -f infra/compose/compose.yaml run --rm --no-deps agent-worker codex -c 'cli_auth_credentials_store="file"' login --device-auth
docker compose --env-file .env.production -f infra/compose/compose.yaml up -d --build --force-recreate agent-worker worker api web
```

Complete the device authorization in your browser with the ChatGPT account/workspace
that has Codex access. The one-shot command overrides the normal worker command; it
does not run migrations or invoke research. Restarting the worker afterward ensures
its app-server processes use the fresh credentials. Check the stored login without
printing its contents:

```bash
docker compose --env-file .env.production -f infra/compose/compose.yaml exec agent-worker codex -c 'cli_auth_credentials_store="file"' login status
```

Login status and worker heartbeat are not proof of successful upstream inference.
Run just the Strategy Researcher test in Settings → Agents, inspect the execution
result, then manually retry the failed research. Preserve `codex-state` across
deployments; do not use `docker compose down -v`. Treat volume backups as secrets.
This follow-up does not require an EA recompile or a new database migration.

`CODEX_AUTHENTICATION_REQUIRED` (including workspace routing HTTP 401) is an
authentication/access failure, not missing MT5 candles or news. It stops model
fallbacks; changing models cannot repair revoked credentials or workspace access.
A fresh sign-in is required, and continuing authorization failures must be resolved
with the account/workspace administrator. No API billing mode is enabled implicitly.

Codex reconnect notices with explicit `willRetry: true` are allowed to finish within
the existing invocation deadline. A terminal typed `serverOverloaded` failure gets
at most three attempts per configured model, with 1/2-second backoff and no deadline
extension. Other errors are not automatically reclassified as capacity errors.
Native delegation, child identity/completion, JSON, validation and trading gates
remain mandatory. Model assignments and permissions are unchanged.

Research drafts now retain bounded, credential-redacted failure details. Failed
drafts no longer display progress or literal null rules. Retrying creates new
evidence; this does not retroactively reconstruct discarded details in old records
or turn a degraded strategy into a validated one. Live Hetzner authentication and
provider inference still need the checks above.

Authentication references: [Codex authentication](https://learn.chatgpt.com/docs/auth)
and [App-server protocol](https://learn.chatgpt.com/docs/app-server).

## Simple strategy-library setup

Open **Research → Strategy research**, select the trading account, consent to
automatic validation and choose **Build my strategy library**. You do not need to
provide a strategy idea. The build prepares research-only broker evidence for
EUR/USD, XAU/USD and BTC/USD independently of the opportunity threshold. Valid
last-session evidence can be used while a market is closed; it never becomes an
entry signal. Missing bindings, exact broker symbols or completed history remain
explicit blockers.

The existing worker/beat pipeline develops candidates from strategy families,
AI and relevant indexed YouTube knowledge, then coordinates independent historical
testing and forward paper observation. The build allows up to three concurrent
candidates and three new research cycles per local budget day, sharing the existing
maintenance ledger and same-active-strategy cooldown. It tries one research cycle per instrument per
build, not unlimited optimisation until a test passes. Provider preparation failures
are recorded once; correct their cause before choosing **Retry library setup**.
Testing can still wait for sufficient independent history or paper outcomes.

Progress is **Developing → Testing → Observing → Ready**, with **Waiting for data**
and **Needs attention** when applicable. Ready requires pinned qualification
evidence, including successful paper validation; an APPROVED label alone is not
enough. Existing qualified strategies are reused. Ready strategies still need
explicit activation on Strategies. Today remains the place for scheduled/manual
scans, setup-based Trade Plans, owner approvals and current trades. No forced
four-hour exit or profitability guarantee is introduced.

The library build is the only broad research-start action. Individual-regime
research lives directly on the instrument cards in **Latest scan · instruments &
regimes**, rather than a second copy of the scan list. **Manual strategy idea
(optional)** opens AI-assisted development only when needed; its draft survives
tab changes and collapsing the panel. Closed optional panels pause their
activity-aware background queries. Evidence stays under **Results & validation**,
activation stays on **Strategies**, and entry approval stays on **Today**.
Overview is an account/performance summary, not a second daily scanner display.
Recurring library maintenance stays optional in Settings → Research automation. The setup
does not change scanner schedules, live permissions, cost assumptions or risk limits.
Its explicit consent enables the account's existing automatic validation policy;
disable that policy to pause further progression. Setup jobs persist across page
changes and restarts. API, web, worker and beat must all run the updated code; the
existing library-maintenance beat task delivers committed work. No database migration
or EA recompile is required for this setup change.
