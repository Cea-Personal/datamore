# Market and economic sources

The Windows worker obtains executable broker quotes, candles, contracts and account
state exclusively from the existing MT5 adapter. Public news is collected by a
separate Python process. Connected Codex plugins supplement research; their OAuth
connections and credentials are not copied into Windows configuration.

## Configured public sources

| Input | Publisher / actual endpoint | Configuration / use |
|---|---|---|
| Economic calendar | [Forex Factory weekly JSON](https://nfs.faireconomy.media/ff_calendar_thisweek.json) | `config/forex-factory.ready.json`; USD/EUR/All events, explicit New York offsets, hourly refresh |
| Calendar backfill | [Forex Factory historical week](https://www.forexfactory.com/calendar?week=oct11.2026) | Same collector; 30 days, missing weeks only, minimum five minutes between requests, resumable SQLite progress |
| Broad FX/metals/crypto reporting | [Octa Trading News](https://www.octabroker.com/markets/news/) | `config/news.json`, source `octa`; latest five linked articles, 15-minute polling |
| Fed monetary policy | [Fed monetary-policy RSS](https://www.federalreserve.gov/feeds/press_monetary.xml) | source `fed` |
| ECB announcements | [ECB press RSS](https://www.ecb.europa.eu/rss/press.html) | source `ecb` |
| Treasury yields | [Fed H.15 daily release](https://www.federalreserve.gov/releases/h15/) | source `fed_rates`; dated nominal 2-year and 10-year observations, not live yields |
| CPI releases | [BLS CPI RSS](https://www.bls.gov/feed/cpi.rss) | source `bls_cpi`; direct retrieval rejected with HTTP 403 in this environment |
| Employment releases | [BLS Employment Situation RSS](https://www.bls.gov/feed/empsit.rss) | source `bls_jobs`; direct retrieval rejected with HTTP 403 in this environment |
| Economic releases including PCE | [BEA RSS](https://apps.bea.gov/rss/rss.xml) | source `bea`; preserves actual release timestamps and official host aliases |
| Bitcoin developments | [CoinDesk RSS](https://www.coindesk.com/arc/outboundfeeds/rss) | source `coindesk`; BTC research reporting |

These require no configured API key. Availability is checked on the machine doing
the collection; this is not a guarantee of availability, completeness, licensing
for redistribution or future provider terms. There is no anti-bot circumvention.
HTTP rejection remains a visible failure, with bounded polling rather than rapid
retries. BLS publication URLs are documented in its [official feed directory](https://www.bls.gov/feed/).

Forex Factory supplies scheduled event risk, not complete news. A historical page's
own declared timezone is accepted only with an exact declared week and unfiltered
coverage; current JSON still must agree with configured New York offsets. Historical
actual/forecast values are retrospective observations received today, not values
known before the release. Backtests must not use these as vintage fundamentals.
The current feed covers the current week only: a missing forward 24-hour interval
near the week boundary stays unknown; no nonexistent next-week feed is assumed.

Octa may give a relative time such as “34 minutes ago” without an exact publication
timestamp. Such records preserve a bounded UTC interval and source label, never a
fabricated exact time. A record confirms that a publisher published a headline.
Market commentary, forecasts and reported claims are not promoted to verified
economic facts. Identical articles do not receive a new original receipt time at
each poll. Revisions remain replayable by receipt time.

The fundamental contracts now distinguish `OBSERVATION` news freshness from
`SCHEDULE` calendar coverage. Fresh news checks do not promise coverage of the next
24 hours or establish that nothing risky happened. Unavailable sources and category
gaps remain explicit; missing employment coverage can block EURUSD analysis.
Fed H.15 identifies the release date separately from the dates of its yield values.
It does not turn a daily close into a current executable quote.

## Connected finance plugins evaluated and used

Read-only calls succeeded on October 20, 2026. Source snapshots, original returned
timestamps and research-only status are retained locally in
`research/output/data-source-evaluation-2026-10-20/plugins.json` (ignored by Git).

| Plugin | Calls actually exercised | Suitable role and limits |
|---|---|---|
| CoinGecko | `get_crypto_news(coinId="bitcoin", limit=5)` | Bitcoin news discovery with headline, publisher, link and publication time. Returned headlines include opinion and duplicate syndication; confirm material claims at the original publisher. Do not turn provider wording into a bullish/bearish verdict or winning probability. |
| Binance | `get_futures_usds_mark_price(symbol="BTCUSDT")`, `get_futures_usds_open_interest(symbol="BTCUSDT")` | Funding, mark/index basis and exchange-specific open interest for research. BTCUSDT perpetual futures differ from Octa's BTCUSD CFD; they are not broker quotes or evidence of institutional orders. A single open-interest snapshot does not establish a trend. |
| Twelve Data | `get_quote(symbol="EUR/USD")`, `get_quote(symbol="XAU/USD")` | Independent FX/gold observations to investigate discrepancies. Use `last_quote_at` for freshness; `timestamp` and `datetime` may label a bar/session, including a different calendar date. Bonds and indices are not supported by this quote tool. |

These calls demonstrate that the connections are usable in this Codex chat, not
that a Windows worker or cloud task can call them. No orders, account mutations,
auth-status secret inspection or connector permission changes were requested.
Plugins may be unavailable in another task environment or constrained by plan,
rate limits, exchange geography or instrument coverage.

Research procedure: first read the private trading system's approved read tools,
then consult the relevant connected plugin if available. Record the instrument,
venue, quote currency, event/observation time, receipt time and missing data.
Deduplicate related headlines; distinguish independent evidence from repeated
reporting. Compare matching observation times, not unmatched live/latest labels.
Investigate disagreements instead of averaging incompatible venue prices.
Use the source playbook in [workflows/finance-sources.md](../workflows/finance-sources.md).

No plugin changes approved strategy versions, hard risk limits, broker settings,
cost verification, probability calibration or execution permissions. The public
collector and MT5 worker continue independently when Codex is unavailable.

## Public acceptance and local validation

The source checks were public HTTPS reads from the development environment, never
MT5 or Hetzner execution. Forex Factory current JSON returned 86 events for the week
of October 18; native October 11 historical collection stored 110 distinct events
at `2026-10-20T20:34:22Z` with a declared Africa/Harare timezone.
Octa, Fed, ECB, BEA, H.15 and CoinDesk passed complete native
collection, producing 41 publication records at `2026-10-20T20:32:33Z`.
BLS direct RSS reads returned 403.
Windows must produce its own timestamped source health; it is not marked passed
by these Mac checks.

Automated tests cover source failures, stale/future/naive timestamps, missing news,
calendar horizon coverage, immutable receipts, revisions, historical replay,
Octa publication intervals, nominal-versus-real Treasury yields, link restrictions,
XML entity rejection, separate quote/trading sessions and safe PAPER preparation.
See the [Windows quick start](WINDOWS_PAPER_QUICK_START.md) for the two operator commands.
