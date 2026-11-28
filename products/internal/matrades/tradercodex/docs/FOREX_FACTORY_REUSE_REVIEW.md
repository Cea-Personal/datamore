# Forex Factory export reuse assessment

Reviewed: 2026-10-17. Scope: the source snapshot in `exports/forex_factory_calendar/`
and Codex Trading's existing fundamental-analysis contracts. This is a reuse review,
not an activated collector or a deployment. The export and Matrades remain unchanged.

## Verdict

**Reuse the parser and missing-week backfill logic after adapting their safety and
storage contracts. Do not import the Matrades application or copy its live cache
policy unchanged.** This export supplies economic-event schedules, not comprehensive
news coverage or released economic values.

The reference contains useful implementation and tests, not a standalone installable
package. Its README identifies 21 copied project files, in addition to the export
README. Several application dependencies and fixtures are intentionally absent.

## Parts worth reusing

| Source | Reusable behavior | Adaptation |
| --- | --- | --- |
| `adapters/news/forex_factory.py` | Sunday-based weeks, locale-independent historical URLs, current JSON normalization, HTML semantic cells and impact icons, explicit calendar timezone, requested-week validation | Replace the model import with a Codex Trading event contract; strengthen timestamp validation and retain provenance/release fields |
| `modules/research/forex_factory_service.py::backfill_forex_factory` | Determine missing weeks, newest missing week first, reuse completed periods across restarts, recheck concurrent completion, bound request time and week count, retain successful work, stop a batch on HTTP 401/403/429 | Use typed results, shared rate controls, persistent cooldowns and provider-scoped coverage; separate live refresh from historical reuse |
| `modules/research/forex_factory_archive.py` | Immutable historical generations, period metadata, collection timestamp, concurrent publication without overwriting an existing file | Validate records and hashes on read; permit new generations for updates; use SQLite coverage/revision indexing and verify Windows publication behavior |
| `modules/strategies/calendar_evidence.py` | Explicit missing-date reporting and a one-day boundary buffer | Use UTC interval contracts, stable event IDs, an as-of cutoff and verified source coverage; calendar completeness alone must not imply news readiness |
| Exported parser/archive/backfill tests | Synthetic feed rows, malformed pages, full-week declarations, uncertain times, compression, archive reuse, concurrency, partial failures and resumption | Port the relevant assertions and replace application/database fixtures with Codex Trading fixtures |

Do not carry over the FastAPI routes, web UI, Celery tasks, Redis, SQLAlchemy store,
connection/owner management, or the exported `pyproject.toml`. The target project
does not need those application layers. A small collector with an explicit command
and a bounded refresh loop can operate independently on Windows. Do not run the
export's scheduled workers or import a running Matrades installation.

## Required changes before production use

### 1. Refresh current schedules without discarding history

`forex_factory_service.py:33` looks for any archive covering today's date and returns
it at lines 34–36 without a freshness check or a provider request. The archive also
keeps one immutable file per period (`forex_factory_archive.py:144`). A schedule
collected on Monday can therefore suppress updates for the rest of the week.

The isolated probe called the service on two different days of the same week:
only one fetch occurred and the second collection was skipped. The exported
`test_cached_current_week_scrape_skips_provider` deliberately verifies that
research-cache behavior; it is unsuitable as the continuous-monitoring policy.

Keep completed historical coverage reusable, but refresh the current calendar under
an explicit age/rate policy. Append a new observation/generation for provider
changes, preserve first/last collection times, expire old health evidence, and
record reschedules rather than replacing their history. Collect once per provider,
then share the result across the three instruments. Future-horizon gaps at a week
boundary must remain visible.

### 2. Do not infer completeness from an empty current export

`fetch_forex_factory_events` accepts an empty JSON list at
`adapters/news/forex_factory.py:328`. The service's date-range check then passes
vacuously, and the archive derives a full current week from the default feed name.

A synthetic empty response was saved with zero events and subsequently returned
`complete: true` for an interior date interval. Require explicit verifiable coverage
and empty-response semantics; otherwise preserve an unavailable/incomplete status.
An empty custom historical feed declaring exact interval bounds is a separate case
and must not justify accepting an unexplained empty current response. A page's
week heading alone also does not prove that all currency/impact filters and rows
were included.

### 3. Reject or preserve uncertain time interpretations

`_scheduled_at` at `adapters/news/forex_factory.py:276` assigns UTC to a timestamp
with no offset. Codex Trading rejects naive timestamps; do not inherit this silent
assumption. The HTML parser attaches a timezone with `replace` at line 161 without
checking ambiguous or nonexistent local times.

Synthetic probes confirmed both a nonexistent New York spring-transition time and
an ambiguous autumn-transition time were accepted with `time_precision="EXACT"`.
Require an offset or a validated timezone/disambiguation policy; otherwise reject
the row or retain an uncertainty interval. Preserve the existing DAY/UNKNOWN
intervals for tentative/all-day/date-marker events. Do not collapse them to a
midnight point with only the standard short event blackout window.

### 4. Extend the data and evidence contracts

The exported `EconomicEvent` (`modules/analysis/models.py:21`) carries schedule
name, currency, impact, timing precision and source label. It does not retain
actual/forecast/previous values. The JSON normalizer omits those fields even when
present in the input; this is also documented in the exported research guide.
This is an intentional schedule-only limitation, not evidence of macro surprises.

Codex Trading additionally requires stable fact/record IDs, observation and receipt
timestamps, source URL, payload hash, revision, validity and explicit feed status.
Add an internal calendar DTO preserving the source values and uncertainty metadata,
then adapt it to `FundamentalBundle` rather than treating `EconomicEvent` as a
drop-in replacement. Record unknown values as unknown. HTML result columns require
additional parsing if release-value analysis is wanted.

Preserve `RETROSPECTIVE_SCHEDULE_NOT_VINTAGE` on historical downloads. A backfilled
event date is not its discovery timestamp. The existing historical coverage helper
has no as-of argument: callers must separately enforce receipt-time eligibility.
Codex Trading's current fact analysis checks `source.received_at <= as_of`; maintain
that protection, including for later schedule revisions.

### 5. Validate archived coverage before reusing it

`ForexFactoryArchive.find_covering_date` and `list_periods` read JSON bounds without
verifying a payload hash or validating every stored event. A synthetic modification
to a saved impact classification was accepted on the next read. Use validated
manifests, normalized event validation, hashes and revision-aware queries before
coverage can satisfy any trading gate. Hashes provide consistency checks, not
authentication against an actor able to rewrite both payload and manifest.

The current deduplication key is `str(event)` in `calendar_evidence.py:25`.
Replace this with stable source identifiers plus explicit revision handling.

### 6. Keep the integration small and fail closed

The backfill already has a 54-week bound, a 60-second overall fetch budget and
per-request timeouts. It does not implement shared request pacing, persisted
Retry-After/cooldown state or a continuous current-feed refresh policy. Add these
without bypassing access restrictions. Provider refusal must leave gaps visible.
Bound response sizes and validate any configured custom endpoint and redirect
destination; do not persist credentials in URLs or diagnostic output.

The archive publishes with `os.link`; the macOS concurrency test passed. Windows
filesystem, restart and source-access acceptance must be tested separately. Do not
claim that historical pages are accessible from Hetzner based on this review.

## Fit with the current engine

The target boundary is `src/codex_trading/intelligence/fundamental.py` and
`intelligence/models.py`, not execution or strategy activation. A calendar adapter
may declare economic-calendar coverage only for the currencies, intervals and
instruments it has actually checked. Global `ALL` events need explicit relevance
rules for EURUSD, XAUUSD and BTCUSD.

The production policy currently does not trust Forex Factory/Fair Economy source
hosts. Any addition must be explicit and limited to this source; it must not
disable existing source validation. Calendar coverage must not be relabelled as
general market, geopolitical, central-bank-release or crypto-news coverage. Those
collectors and category-specific coverage policies remain separate work.

In particular, the exported worker task advertises `news.read` and derives `fresh`
from a nonzero event count (`apps/worker/app/tasks/forex_factory.py:118`). Do not
carry that reporting into this project: an old populated calendar is neither a
fresh collection nor evidence of broader news coverage.

## Validation performed

All provider calls were mocked; real socket connections were disabled. No broker
calls, trades, Telegram delivery, service startup, deployment or Matrades application
execution occurred. Project dependency/configuration files were not changed.

The export is incomplete as an application: `packages.shared.domain_types` and the
database fixture/application imports are absent. Its HTTP/test dependencies are
also absent from Codex Trading's locked environment. A temporary isolated Python
3.12 environment supplied HTTPX 0.28.1, Pydantic 2.14.1, pytest and pytest-asyncio.
The original parser/archive/service source and test functions were loaded without
editing the export. The exact exported `EconomicEvent` class was extracted for
isolation, with its missing `AwareDateTime` alias substituted by Pydantic's
`AwareDatetime`; this is an explicit test limitation, not verification of the
missing Matrades domain module.

**67 existing tests passed; 4 cases were explicitly deselected.** The excluded cases
need unavailable Matrades application/database/configuration components:

- `test_complete_archive_needs_no_provider_calls_or_history_configuration`
- `test_research_context_reuses_covered_historical_events`
- `test_strategy_backfill_uses_only_the_owned_configured_connection`
- `test_manual_scrape_backfills_the_configured_research_range`

Seven additional synthetic probes documented the naive timestamp assumption,
omitted release values, two DST precision issues, lack of current-week refresh,
unchecked archive modification and empty-feed coverage behavior. These probes
demonstrate review findings; they are not assertions that this behavior is safe.
The local harness and evidence are retained in `var/reviews/forex_factory_reuse/`.

Codex Trading's existing fundamental-data and Trade Assurance tests also passed:
`85 passed` using `.venv/bin/python -m pytest
tests/intelligence/test_fundamentals_data.py tests/assurance -q`. This is a regression
check of the current contracts, not proof of an integrated Forex Factory adapter.
`git diff --check` passed. The only versioned-project addition from this review is
this assessment document; the local evidence directory is Git-ignored.

No current live Forex Factory response or historical network download was tested
during this review. Previous real-access statements in the exported documentation
belong to that project's earlier validation and have not been repeated here.

## Recommended port order

1. Define typed event, coverage, revision and backfill-result contracts, including
   uncertain timing and source receipt timestamps.
2. Adapt the existing JSON/HTML parser and its tests; fix timezone handling and retain
   the required source fields.
3. Add immutable observations with SQLite indexing, integrity checks and resumable
   historical coverage. Reuse the missing-week planner and failure handling.
4. Add a rate-limited current-calendar refresh loop and explicit diagnostic/import/
   backfill commands. Keep network collection opt-in and mocked in unit CI.
5. Adapt to the fundamental engine; test stale/empty feeds, unknown timing,
   reschedules, revisions, restart/resume and historical replay without look-ahead.
6. Perform separate source-access and Windows acceptance before operator activation.

This assessment does not enable a collector, change runtime policy, establish
complete news coverage, approve a strategy or authorize an order.
