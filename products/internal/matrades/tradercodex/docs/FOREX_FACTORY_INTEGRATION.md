# Forex Factory calendar integration

This is an optional read-only calendar collector, adapted from the source snapshot
in `exports/forex_factory_calendar/`. It has no runtime dependency on Matrades,
Celery, Redis, a web application or a broker terminal. It does not collect general
news, change strategy approval, change risk limits or place orders.

## Configuration and safety boundary

`config/forex-factory.json` is deliberately disabled. No network request occurs
without both `enabled: true` in an explicitly selected configuration and the CLI's
`--allow-network` flag. Configuration checking, stored-data export, legacy import
and status are offline. No source credentials are needed or accepted.

Before enabling collection, verify the source's IANA calendar timezone and its
unfiltered currency coverage. Do not infer an IANA timezone from a UTC offset or
copy a personalized browser timezone without verifying the export's week boundary.
Set `calendar_timezone` to that verified zone. Set `verified_unfiltered_source` and
`covered_currencies` only after checking that the source covers USD, EUR and global
`ALL` events without currency or impact filters. Unverified observations can be
archived but cannot satisfy the calendar gate.

The default `refresh_seconds` is 3600, `max_age_seconds` is 7200, and the minimum
request spacing is 300 seconds. These are conservative local policies, not provider
latency guarantees. HTTP 401/403/429, redirects, oversized responses, malformed
rows, unknown timezone interpretation and source refusal never establish coverage.
Only the public current export and date-selected calendar pages are permitted;
authenticated endpoints, arbitrary custom URLs, cookies, environment proxy
credentials and redirect destinations are not used. The collector does not bypass
access challenges or provider limits.

SQLite request reservations survive a crash before the response. A separate shared
limiter under the Windows user's `%LOCALAPPDATA%/CodexTrading/locks/` prevents
multiple checkouts from restarting requests to bypass pacing. Local observations
and audit remain in the configured `var/calendar.sqlite3`. The collector takes its
own OS-user lock; it never takes control of an MT5 account. Provider health and
cooldown state are separate for current/history requests, with shared pacing.

## Windows preparation

Use the existing Codex Trading checkout and virtual environment established by
`scripts/windows/Initialize-Trading.ps1`. Run commands from that checkout's root;
no Windows installation directory is assumed. Python 3.12 x64 and the existing
locked dependencies suffice; this collector adds no third-party dependency.

Create a separate local configuration without overwriting an existing one:

```powershell
if (-not (Test-Path 'config/forex-factory.windows.json')) {
    Copy-Item 'config/forex-factory.json' 'config/forex-factory.windows.json'
}
notepad.exe config/forex-factory.windows.json
.\.venv\Scripts\python.exe -m codex_trading.calendar check --config config/forex-factory.windows.json
```

The local `*.windows.json` file is Git-ignored. Perform source verification before
setting the configuration's enabled/coverage fields. Keep all trading emergency
locks active. Calendar configuration does not require MT5 credentials, a demo
account, account switching, Algo Trading changes, or an inbound port.

## Collection and diagnostics

After the operator has explicitly enabled and verified the source configuration:

```powershell
.\.venv\Scripts\python.exe -m codex_trading.calendar collect --config config/forex-factory.windows.json --allow-network
.\.venv\Scripts\python.exe -m codex_trading.calendar status --config config/forex-factory.windows.json
```

`collect` refreshes an expired observation even when that week already exists.
An unexpired, successfully checked observation is reused. Reschedules append a
new immutable snapshot rather than overwriting the original. A failed refresh
makes current source health unavailable; an old cached observation is not silently
substituted for a successful check. `status` reports stored coverage and current
request health; it is not trade approval or proof of comprehensive news coverage.

For a continuous collector, in its own PowerShell window:

```powershell
.\scripts\windows\Start-Calendar.ps1 -ConfigFile config/forex-factory.windows.json -AllowNetwork
```

This starts only the calendar process. Ctrl+C requests graceful shutdown. No task
or service is registered automatically. JSON lifecycle logs rotate at 2 MB with
five backups in the database directory's `logs/calendar.jsonl`; source attempts,
fixed error codes and immutable observations are persisted in SQLite. After three
consecutive failures the loop stops. Investigate source access before restarting.
If the persistent failure limit is reached, an operator can reset the failure
counter; the existing provider cooldown is preserved:

```powershell
.\.venv\Scripts\python.exe -m codex_trading.calendar reset-failures --config config/forex-factory.windows.json
```

The reset does not create a successful collection or valid calendar evidence.
Run only one collector per Windows user, and use the same dedicated session and
startup supervision policy documented in `WINDOWS_OPERATIONS_RUNBOOK.md`. RDP
disconnect, reboot and task supervision have not been tested on Hetzner here.

## Backfill and import

Enter an actual desired increasing UTC interval. The one-day buffer is calculated
in the configured calendar timezone, and downloads cover Sunday–Saturday weeks:

```powershell
$CalendarStart = Read-Host 'Start timestamp with UTC offset'
$CalendarEnd = Read-Host 'Exclusive end timestamp with UTC offset'
.\.venv\Scripts\python.exe -m codex_trading.calendar backfill --config config/forex-factory.windows.json --start $CalendarStart --end $CalendarEnd --allow-network
```

Only missing/unverified weeks are requested, newest first. Requests respect shared
spacing; a batch can finish partially with `COOLDOWN` and exit code 2. Rerun the
same interval after the cooldown: verified weeks are reused after restart. There
are a configurable week-count limit and a 60-second maximum batch budget. Filtered
or ambiguous historical pages remain unverified; no rows or missing weeks are
invented. A current/future-week boundary may remain missing; the current-week
export is not a future-week or full historical API.

To resume a rolling historical download automatically, set `history_days` to the
reviewed lookback (up to 365) in the local configuration before `run`. The default
is 0, disabled. Each cycle gives the current feed priority, then attempts missing
history under the same pacing and batch limits. It does not redownload verified
history on every cycle. Future weeks and inaccessible pages remain explicit gaps.

An existing Matrades full-week JSON archive can be imported without running
Matrades or fetching the provider. Select the actual archive file locally:

```powershell
$CalendarArchive = Read-Host 'Full path to the existing calendar archive JSON'
.\.venv\Scripts\python.exe -m codex_trading.calendar import-archive --config config/forex-factory.windows.json --input $CalendarArchive
```

Imports are unverified by default. After reviewing an archive's complete source
scope, an operator may add `--accept-retrospective-coverage`; the configuration
must already declare verified unfiltered scope. This permits reuse as retrospective
historical coverage, never as a current observation or as-known-at-the-time data.
Partial-week archives, inconsistent row counts and credential-bearing/unknown
source endpoints are rejected. The original collection timestamp is retained as
metadata, but availability is the import timestamp; import cannot backdate discovery.

## Intelligence integration

`StoredCalendarSource` projects only `ECONOMIC_CALENDAR` facts and coverage for
EURUSD (USD/EUR/ALL) and XAUUSD/BTCUSD (USD/ALL). Missing currency scope, failed
requests, stale data, archive corruption and insufficient future horizon remain
unavailable. There is no claim that an empty news search proves absence of risk.
Source checking and publishing timestamps are distinct: without a provider's own
release/update timestamp, only collection availability is established.

The default intelligence policy remains unchanged and does not trust Forex Factory.
`config/intelligence.forex-factory.example.json` is a separate reviewable example
adding only `www.forexfactory.com` to the existing source allowlist. It is not
discovered or activated automatically. Any production policy change is an operator
action. The source is a secondary calendar aggregator, not an official release.

For stored-data reporting, the intelligence CLI accepts an explicit
`--calendar-config config/forex-factory.windows.json` alongside its existing
`--config`, `--account-ref`, `--as-of` and market-history arguments. Calendar
snapshots are filtered by collection time; a download made today cannot fill a
past replay's missing information. Facts retain source hashes and snapshot/event
references. Tentative/day-only/unknown event times carry blackout intervals rather
than invented exact midnight release times.

For continuous trading analysis, an operator may explicitly set `calendar_config`
in the reviewed worker JSON to `config/forex-factory.windows.json` and select an
approved intelligence policy. The worker only reads stored observations; slow HTTP
collection is outside protective position management. Existing fundamentals are
merged, preserving conflicting observations. Missing calendar/news coverage still
blocks the existing gates; strategy approvals and execution/risk limits do not change.

An optional standalone calendar-only bundle can also be exported atomically:

```powershell
.\.venv\Scripts\python.exe -m codex_trading.calendar export --config config/forex-factory.windows.json --output var/fundamentals-calendar.json
```

This does not overwrite other news inputs. Re-exporting a cached snapshot does not
renew its receipt timestamp or validity. The current policy requires 24 hours of
future calendar coverage; the single weekly feed therefore leaves a visible gap
near the end of its week, including for Bitcoin. Do not weaken that gate to make a
report ready. Central-bank releases, wider news and Bitcoin developments still
need their own collectors and coverage evidence.

## Candidate supplementary news source: Octa

Operator note, 2026-10-20: include [Octa Trading News](https://www.octabroker.com/markets/news/)
in the sources to evaluate for broader market news. The public listing was checked
and contains macroeconomic, currency and gold reporting/commentary. Treat it as a
candidate secondary source; confirm article-level attribution and distinguish
reported facts from forecasts or interpretation. Broker prices continue to come
from MT5 rather than article price quotations.

Before implementing collection, verify a permitted access method (API, RSS or
website access), access terms, timestamp/timezone precision, update latency,
historical availability and coverage of EURUSD, XAUUSD and BTCUSD. No API, RSS feed,
backfill capability or complete Bitcoin coverage has been established by this note.
Preserve original publisher/author, article URL, publication/update and collection
timestamps, and deduplicate syndicated reports across sources. Historical imports
retain their actual receipt time and cannot fill gaps in past point-in-time evidence.

Octa news availability does not establish official central-bank release coverage,
economic-calendar coverage or absence of event risk. Missing/stale coverage stays
explicit. This is a recorded source candidate only: no collector, trusted-host
permission, production configuration or trading authorization was enabled.

## Acceptance and recovery

Offline regression tests (no provider access):

```powershell
.\.venv\Scripts\python.exe -m pytest tests/calendar -q
```

Separate opt-in Windows acceptance makes one real current-feed request in an
isolated temporary archive, then checks restart reuse and the calendar-only
projection. It preserves the existing configuration/archive and shared rate limit.
Run after reviewing the public-source configuration, with any current collector
stopped gracefully and the cooldown respected:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/integration/test_calendar_windows.py --calendar-integration --calendar-config config/forex-factory.windows.json -vv -ra --tb=short --no-showlocals
```

Expect three passed tests, not skips. `COOLDOWN`, blocked requests or invalid
timezone/scope mean acceptance is incomplete; do not bypass limits or rewrite
assertions. This suite does not initialize MT5 or alter any trading account. It is
separate from the existing 16 read-only MT5 tests and two demo-readiness tests.

The existing `Backup-Trading.ps1` includes `var/calendar.sqlite3` via SQLite online
backup when the database is under `var`. Restore into a new directory, preserve the
emergency trading lock, and verify payload hashes and source health before use.
Restoring or copying archives never refreshes their timestamps. Preserve the shared
provider limiter across restarts; do not delete it to force retries. The immutable
calendar audit has no automatic deletion policy: archive verified backups under
the operator's retention policy before considering an explicit migration.

Actual source access from Hetzner, Windows reboot/RDP behavior and Windows-native
acceptance remain operator work. Local synthetic tests cannot establish them.
