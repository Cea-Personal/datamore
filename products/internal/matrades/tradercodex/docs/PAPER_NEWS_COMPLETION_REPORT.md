# PAPER configuration and public-source implementation

Date: October 20, 2026. Supplement to the completed Stages 1–8; no Stage 9,
broker orders, account switching, strategy activation or deployment.

## Delivered

- One offline preparation step derives private account/server bindings from the
  existing Windows environment, retains base policies/credentials, and translates
  supplied Octa contracts, observed candle anchors, quoted/traded hours, dated DST
  exceptions and short-sample spread observations into separate PAPER files.
- Unverified slippage/cost assumptions, unknown transition hours and historical
  session coverage stay explicit. Risk lockouts remain active; no simulated-entry
  authorization is manufactured. Preparation refuses account rebinding or concurrent
  workers and never renews evidence merely because the command ran again.
- Separate quote and trading schedules prevent quoted candles during entry recesses
  from being misclassified. Unverified quoting hours do not fall back to trade hours.
- Forex Factory current collection and paced resumable backfill reuse the existing
  port. Historical parsing now handles official static week metadata, blank release
  cells and modern `data-event-id` identities, including repeated same-day speeches.
- A separate bounded public-source collector implements Octa, Fed, ECB, BLS, BEA,
  CoinDesk and the actual Fed H.15 release. No arbitrary endpoints, JavaScript
  execution, OAuth export, proxy authentication or unbounded retry loop is added.
  Source failure, publication precision, UTC receipt time, immutable revisions and
  replay availability are persisted. Calendar horizon and news freshness are distinct.
- The PAPER launcher supervises the existing worker and starts a separate source
  process. Source logs rotate and provider health joins existing operational health.
  Foreground shutdown requests both processes to stop; bounded source termination
  is tested. Existing account supervision and emergency protection remain in use.
- CoinGecko, Binance and Twelve Data read tools were exercised for research. Their
  data is kept separate from broker prices and production configuration. A reusable
  [source playbook](../workflows/finance-sources.md) documents the permitted uses.

## Validation

Offline validation uses synthetic fixtures and blocks network access. Tests cover
missing/failed/stale/future feeds, conflicting source IDs, UTC publication intervals,
receipt-time replay, duplicate/revised publications, dated nominal Treasury yields,
calendar coverage, separate quote/trade hours, preserved risk limits/credentials,
account rebinding refusal, duplicate-worker refusal and bounded launcher shutdown.

Final offline run: **933 passed, 21 external integration cases deselected** in
26.98 seconds. Ruff lint and formatting passed for 176 files; strict mypy passed
for 104 source files. All three new module CLI help commands passed. No dependency
was added. Source
collection checks are separate public HTTPS probes from macOS, not the excluded
Windows integration tests. The prior operator-reported MT5 result is not reclassified
as a new Windows pass.

One intermediate run overlapped the native source probe and encountered the real
collector lock in six tests. Unit collectors now receive isolated real lock paths;
production retains its shared lock, with an explicit duplicate-collector regression
test. The final full suite passed after that isolation fix.

Public checks: Forex Factory's current source returned 86 events. Native historical
collection completed at `2026-10-20T20:34:22Z` with 110 distinct provider IDs for
October 11, declared Africa/Harare timezone, verified unfiltered week coverage and
the `RETROSPECTIVE_SCHEDULE_NOT_VINTAGE` label. The existing minimum five-minute
provider interval was retained during validation.
Octa, Fed, ECB, BEA, H.15 and CoinDesk completed native collection at
`2026-10-20T20:32:33Z`, producing 41 publication records. BLS directly rejected requests with HTTP 403;
no bypass is used and no full coverage claim is made.

## Remaining operational limits

The operator must copy the update to Windows and use the
[quick-start commands](WINDOWS_PAPER_QUICK_START.md). No Windows process, reboot,
RDP recovery or MT5 restart acceptance was executed here. Initial use is protected
PAPER observation. Historical strategy evidence and exact-version PAPER approvals,
current verified costs and all required source/history coverage remain entry gates.
LIVE remains disabled. No provider or plugin establishes profitability.
