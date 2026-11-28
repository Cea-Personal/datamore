# Review of the supplied broker setup observation

Source: operator-supplied MT5 report from Octa Markets Incorporated, USD account,
2026-10-20 11:36:34–11:52:00 UTC. This review used the supplied file and local replay;
the development host did not connect to the terminal or place an order.

## Observed spreads and contracts

| Symbol | Point | Contract size | Accepted quotes | Median / p95 points | Maximum points |
|---|---:|---:|---:|---:|---:|
| EURUSD | 0.00001 | 100,000 | 172 | 14 / 14 | 14 plus binary-float noise |
| XAUUSD | 0.01 | 100 | 180 | 32 / 32 | 32 |
| BTCUSD | 0.01 | 1 | 180 | 3,100 / 3,100 | 3,540 |

The typical corresponding price spreads were 0.00014, 0.32 and 31.00 respectively.
Bitcoin's widest observed price spread was 35.40. These are observations from this
window, not current prices or approved trading caps. On the reported standard USD
contracts, the indicative spread-only price P&L at one lot is about USD 14, 32 and 31
at those typical spreads, before other fees or slippage. Use the broker profit API
for actual sizing; the lot specifications are not interchangeable.

A 3,100-point Bitcoin threshold would have excluded the two observations at 3,410
and 3,540 points. Raising it to 3,540 solely because that was the maximum would not
establish positive expectancy. A strategy's approved cost envelope and representative
multi-session observations must support the final cap. No `max_spread_points` map
was approved or applied by this review.

Eight EURUSD requests were correctly rejected as stale; gold and Bitcoin had no
recorded quote errors. The report does not establish the cause of those stale
responses. Keep the existing freshness guard. If rejections persist, inspect actual
feed updates, connectivity and the EURUSD clock diagnostic rather than increasing
the permitted price age.

## Current-window anchor candidates

Every supplied opening was checked against these grids in the declared broker time
basis. All three instruments have compatible grid phases. Bitcoin has additional
weekend bars; different bar counts are not different grid phases.

| Timeframe | Candidate opening in UTC | Corresponding broker wall-clock opening |
|---|---|---|
| D1 | 2026-10-08 21:00 | 2026-10-09 00:00 |
| H4 | 2026-10-18 21:00 | 2026-10-19 00:00 |
| H1 | 2026-10-20 00:00 | 2026-10-20 03:00 |
| M15 | 2026-10-20 08:45 | 2026-10-20 11:45 |
| M5 | 2026-10-20 10:40 | 2026-10-20 13:40 |

Compare these closed-bar openings with the MT5 charts and verify the actual broker's
timezone/DST rules before declaring the anchors broker-verified. The supplied
Europe/Helsinki setting is operator configuration; a consistent window alone does
not prove that it matches the broker's year-round policy. The candidate compact
dotenv line is saved separately under
`research/output/broker-setup-review-2026-10-20/candidate-bar-anchors.env.txt`.
It was not copied to `.env.windows` or activated.

After that confirmation, save the verified map as a single
`CODEX_TRADING_MT5__READ_ONLY__BAR_ANCHORS` entry in `.env.windows` and rerun the
16 read-only integration tests. Keep the worker's entry guards active.

## Session and cost gaps

Every accepted sample has session `UNKNOWN`. A broker-verified trading-session
schedule is still required. In MT5, inspect each symbol's Specification trading
hours or obtain the broker's published schedule, including breaks and timezone.
Do not infer Bitcoin's broker availability from the underlying cryptocurrency's
24/7 market. Do not copy forex hours onto gold or Bitcoin.

The inspected history is marked incomplete because the probe includes currently
forming candles and lacks verified session/grid declarations. Excluding the open
candle is expected. Potential gaps on weekends require session verification, not
invented bars or an assertion that all broker history is corrupt.

All three symbols report `swap_mode: 0`, the disabled swap-calculation mode. Gold
still stores long/short raw values -5.83/-2.65 and Bitcoin -200/-200. The mode governs
the interpretation; do not copy those coefficients into USD-per-lot costs as active
charges. See the [MetaQuotes swap-mode definitions](https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants).
This terminal observation does not establish absence of every broker funding or
administrative charge. Obtain terms for the exact account type. Commission and
realized slippage are also unestablished by this report. Costs remain unverified.

`margin_initial: 0` likewise is not evidence of zero margin requirements; the broker
calculation API and the actual contract model determine margin for a proposed size.

## Precision correction

Seven EURUSD quotes contain tiny native binary-float artifacts such as
`1.1207799999999999`. The original decimal conversion turned these into a reported
spread of `14.00000000001` points, which could falsely exceed an exact 14-point cap.

The patch normalizes only float values immediately adjacent to the declared decimal
price grid. Its bound is the smaller of two native floating-point units and
one hundred-millionth of a displayed point. Exact decimal inputs and genuinely
finer/wider float prices are preserved. Neither spread thresholds nor freshness
limits are increased. Historical tick receipts without precision metadata remain
unchanged. Replaying the recorded floats yields a maximum EURUSD spread of exactly
14 points; this replay is not a new broker observation.

To apply the correction with the worker stopped:

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
Expand-Archive -LiteralPath '.\codex-mt5-quote-precision-fix.zip' -DestinationPath '.' -Force
$env:PYTHONPATH = (Resolve-Path '.\src').Path
.\.venv\Scripts\python.exe -m pytest -m 'not integration and not calendar_integration' -q
```

Once offline checks pass, repeat the original read-only Windows suite:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/integration/test_mt5_windows.py --mt5-integration --mt5-env-file .env.windows --mt5-symbols EURUSD,XAUUSD,BTCUSD -vv -ra --tb=short --no-showlocals
```

The structured research review retains the attachment hash, supplied observations,
local-replay result and explicit unverified statuses. No account details, production
cost records, strategy authorizations or risk permissions were changed.

Development verification: 886 offline tests passed, 21 external integration cases
deselected; Ruff lint/format and strict mypy (101 source files) passed. Nine new
regression cases reproduce the supplied float artifacts, preserve genuine extra
precision and verify that the exact assurance spread cap still rejects excess.
Actual Windows acceptance of this patch remains an operator check.

## Subsequent operator-reported weekly session hours

The operator subsequently supplied these hours in the conversation and confirmed
they were copied from MT5 Market Watch. They are recorded separately from the
earlier JSON observation; they were not retrieved or verified by the development
host. Times remain on the reported session clock,
not UTC. `24:000`/`24.00` were interpreted as 24:00, the end of that weekday.

| Symbol | Days | Quoting hours | Trading hours |
|---|---|---|---|
| EURUSD | Monday-Friday | 00:00-24:00 | 00:05-24:00 |
| EURUSD | Saturday-Sunday | Closed | Closed |
| XAUUSD | Monday-Friday | 01:00-24:00 | 01:00-24:00 |
| XAUUSD | Saturday-Sunday | Closed | Closed |
| BTCUSD | Monday-Friday | 00:00-24:00 | 00:05-24:00 |
| BTCUSD | Saturday | 02:00-24:00 | 02:00-24:00 |
| BTCUSD | Sunday | 00:00-03:30; 04:00-24:00 | 00:05-03:30; 04:00-24:00 |

The normalized transcription is in
`research/output/broker-setup-review-2026-10-20/operator-session-hours.json`.
It contains separate quoting/trading windows in seconds with Monday=0. Start
boundaries are inclusive; end boundaries are exclusive. It is a research draft,
not a loadable `ScheduleFile`. No environment, production policy, account binding,
worker state or trading permission was changed.

The broker's 2026 publications now support the Europe/Helsinki mapping; see the
dated-notice update below. Before activating a runtime schedule, bind it to the
actual server, record its verification/validity interval, and include applicable
holiday or exceptional closure overrides. Current weekly hours cannot establish
historical holiday hours or a historical effective date. Fee verification remains
separate.

Quoting and trading hours must remain distinct: EURUSD/BTCUSD may publish quotes
during their first five non-trading minutes. The current `VerifiedSchedule.windows`
contract represents trading sessions and is also used by historical candle gap
validation. It has no separate quoting-window field. Do not feed the draft into
that contract or replace trading windows with quoting hours: historical coverage
needs that distinction implemented before these differing hours are activated.
This review records the limitation without changing runtime behavior.

## Dated 2026 broker notice resolves the seasonal-policy question

Checked 2026-10-20: [Octa's October 15 announcement](https://www.octabroker.com/company/news/wintertime-schedule-change/)
specifies EET server time during October 25-November 1. EURUSD's group opens at
23:05 on the preceding day and closes at 23:00; gold trades 00:00-23:00. Bitcoin
and adjusted quoting hours are not listed. Do not infer either from the other rows.

Together with [Octa's spring announcement](https://www.octabroker.com/company/news/trading-schedule-changes-summer-shift-2026/),
this supports `Europe/Helsinki` as the implementation of the published EET/EEST
policy. Prefer this dated notice over the conflicting generic-page October 31
statement. The structured draft retains both references and the discrepancy.

This establishes published policy, not an observed terminal transition or a complete
runtime schedule. Separate quoted/traded hours, dated overrides, validity and server
binding still need integration. No runtime settings were changed.

## Subsequent commission and published overnight-policy confirmation

The operator confirmed that Octa charges no separate trading commission for its
Forex/CFD accounts. The [official Octa FAQ](https://en.octabroker.com/education/faq/),
checked through indexed official content on 2026-10-20, supports zero separate
trading commission and says its accounts are swap-free. This updates the evidence
available after the original observation report; it does not change that report's
historical assertion that quotes alone could not establish the fee terms.

Record a separate commission of zero for this reviewed Forex/CFD cost proposal.
Broker spread markup is already part of the bid/ask spread; do not charge it a
second time as commission. The published swap-free policy is consistent with all
three supplied `swap_mode: 0` values. Inactive raw long/short swap coefficients
must not be promoted to active fees. These statements do not cover share dealing
or copy-trading service fees and do not prove historical fee schedules.

Spread remains a cost and varies by instrument. Realized slippage is unmeasured;
research needs a documented assumption or existing execution evidence. No trade
should be placed to obtain this evidence. An approved complete runtime cost record
still needs its account/server binding, validity interval and reviewed spread/
slippage assumptions. It was not created or activated by this review. The evidence
is saved as `research/output/broker-setup-review-2026-10-20/operator-fee-terms.json`.
