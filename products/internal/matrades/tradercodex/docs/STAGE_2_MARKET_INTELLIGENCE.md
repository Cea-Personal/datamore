# Stage 2 — deterministic market intelligence

This stage produces research observations and conditional scenarios, never orders or
claims that a setup is profitable. It reuses Stage 1's `HistoryStore` and `Candle` schemas.
No MT5 adapter, network daemon, web frontend, ML framework or trading strategy is added.

## Run from existing Stage 1 data

Install the locked project as before. The independent command is `codex-intelligence`, or
use the module form below. All five required frames are D1, H4, H1, M15 and M5. Additional
timeframes M1, M30 and W1 are supported by the library. Collect real history with the existing
Stage 1 commands before expecting populated reports. Missing series produce UNKNOWN
context and explicit no-trade reasons; they are never replaced with sample prices.

PowerShell from the project root:

```powershell
$accountRef = Read-Host 'Stage 1 account_ref hash (not account login)'
$cutoff = (Get-Date).ToUniversalTime().ToString('o')
.\.venv\Scripts\python.exe -m codex_trading.intelligence.cli --account-ref $accountRef --as-of $cutoff --symbol ALL
```

Defaults: `config/intelligence.json`, history `var/market/mt5`, reports
`research/output/intelligence/<symbol>/<report_id>/`. `--env-file`, `--history-root`,
`--config`, `--fundamentals` and `--output-root` accept explicit paths. `--replay` permits
analysis of historical bars collected after the cutoff, with that assumption recorded.
Fundamental facts always retain their actual publication/receipt times, including replay.
Naive timestamps fail. CLI exit 0 means reports were produced, **not** that data is ready
or a trade was approved; inspect `ready` and `no_trade_reasons`. Errors return 2 and a fixed
message without credentials or raw exception text.

Each artifact directory contains `outlook.json`, `outlook.md`, and one annotated SVG per
available timeframe. Charts include closed OHLC, UTC times, key levels, confirmed pivots
and recent structure events. They contain no scripts, remote assets or fabricated data.
All artifacts are staged before publishing their directory. The report ID binds inputs,
cutoff, policy and replay mode; the policy and used-candle hashes support reproduction.

## Timing and data quality

Only candles with close time at or before the common as-of cutoff are used. Optional
per-candle `available_at` timestamps must be ordered and no earlier than candle close.
Recorded latency delays confirmation; missing delayed candles block readiness. Default
replay assumes bar-close availability and does not claim that historical feed latency
was measured. Appending/changing future candles cannot affect earlier feature/structure
results. Source collection time and normalized used-candle hash remain separate evidence.

Normal analysis rejects data not collected by the cutoff. The Stage 1 reader verifies
Parquet hashes and chooses the latest available generation at overlaps; it rejects mixed
broker mappings/server identities and preserves unknown completeness. Closed history can
remain complete when the **only** Stage 1 issue was an explicitly excluded forming tail;
unknown grids or actual gaps cannot be upgraded. Mixed validation policies remain UNKNOWN.
No interpolated candles or cached executable quotes are introduced.

Indicator readiness requires at least 200 closed bars. Staleness is configurable in
timeframe durations (default 1.5); gaps/unknown coverage, missing frames, uncertain regimes,
conflicting D1/H4 direction or unavailable fundamental coverage block outlook readiness.
Analytical readiness is not authorization, strategy validation or portfolio approval.

## Deterministic definitions

- EMA 20/50/200, Wilder RSI 14, MACD 12/26/9, Wilder ATR 14, ADX 14 and Bollinger 20/2
  use the existing `ta` dependency. Warm-up values remain unavailable, not filled with zero.
- Volatility ratio is current relative Bollinger width divided by the **preceding** 50-bar
  median. Ratio <= 0.75 is compression, >= 1.5 expansion. Those states take precedence.
  Otherwise ADX >= 25 and close/EMA50/EMA200 alignment identifies bullish/bearish trend;
  ADX <= 20 identifies ranging. Intermediate/missing evidence is UNKNOWN. Thresholds are
  configurable, provisional research definitions, not calibrated performance claims.
- Strict pivot highs/lows require two left and two right bars by default, with unique
  extremes. Formation belongs to the pivot bar; confirmation is the rightmost required
  bar's close/recorded availability. Successive confirmed pivots classify HH/HL/LH/LL and
  equal levels separately. There are no hindsight pivots available before confirmation.
- A first close beyond an unconsumed confirmed swing is BOS; an opposite established
  structure break is CHoCH/structural reversal. Same-direction breaks indicate continuation;
  a first direction is establishment. Broken levels are consumed once. A return through
  the broken level within three bars is a failed breakout.
- Equal confirmed highs/lows are within 0.1 ATR by default. A wick through a still-unbroken
  swing followed by a close back is a sweep and reclaim. These are potential liquidity
  **inferences**, not observations of institutional orders, order books or stop quantities.
- Support/resistance zones extend 0.15 ATR around confirmed pivots (bounded to remain
  positive). Range boundaries use the last 20 closed bars; breakout/retest indicators use
  **prior** range boundaries, excluding the tested candle.
- Displacement requires body >= 1.5 preceding ATR and body/range >= 0.65. Supply/demand is
  the immediately preceding opposite candle's full range, confirmed by displacement.
  A three-bar imbalance requires a gap between bar 1 and bar 3 and displacement in bar 2.
  It is a price-gap definition, not proof of unfilled orders or a guaranteed future fill.
- Confirmed closes below support/demand/bull gaps/equal lows, or above corresponding
  resistance/supply/bear gaps/equal highs, invalidate those zones. Reference highs/lows
  expire only. Levels carry symbol, ID, type, zone, timeframe, formation/confirmation,
  status, expiry/invalidation rules and source pivot IDs; default lifetime is 100 elapsed
  timeframe durations. Replaying a prefix recomputes status without future invalidation.
- Prior day/week extrema use complete UTC calendar periods. Session extrema require
  complete, contiguous closed-bar coverage of the relevant interval. Current-session
  prefixes are explicitly named CURRENT_SESSION and expire at session end. Missing
  periods never masquerade as complete highs/lows.
- Default **analytical** sessions are Tokyo 09–18, London 08–17, New York 08–17 in their
  IANA time zones. DST is handled by ZoneInfo. These are configurable research windows,
  not broker availability, venue definitions or holiday promises. Stage 1 broker session
  verification still governs whether prices could be executable.
- Trendlines use the two latest confirmed like-kind pivots, projected by bar index, only
  while all subsequent closes respect the line. RSI divergence compares RSI at successive
  confirmed same-kind price pivots; the observation is available only at confirmation.
- Rejection candles require a wick >= twice body, >= half range and a close in the
  opposite 40% of the candle. Engulfing requires the current opposite body to encompass
  the preceding body. Consolidation requires prior range width <= 4 ATR.
- Relative tick volume divides current tick volume by the preceding 20-bar mean. It is
  participation evidence, not consolidated market volume. VWAP is unavailable by default.
  With `real_volume_verified=true` and complete positive real volume, the engine reports
  a UTC-day typical-price/real-volume **bar proxy**, not a true trade-by-trade VWAP.

Correlated indicators are not counted as independent profitability evidence. Report
confidence is explicitly a rule-based observation label, never a percentage win probability.

## Fundamental ingestion and evidence

`FundamentalSource.collect(symbol, as_of)` is the provider interface. `FileFundamentalSource`
implements validated local ingestion without network access; `config/fundamentals.example.json`
is intentionally empty. No live news subscription, API credentials or economic-feed coverage
has been configured or claimed. Operators/provider adapters must collect actual licensed
or public data before populated fundamental analysis is possible.

The typed categories cover calendar, central banks, inflation, employment, interest rates,
Treasury yields, USD/EUR, geopolitics, market news, crypto and risk sentiment. Instrument
focus sets are explicit in `fundamental.py`. EURUSD requires ECB/Fed/macro/rate/FX coverage;
gold emphasizes US rates/yields/USD/inflation/geopolitics; BTC emphasizes crypto/sentiment
and macro coverage. No directional price forecast is inferred merely from a headline.

`FundamentalBundle` has two independent collections:

1. `facts`: stable ID/revision, category, symbols, brief statement, confirmation flag,
   public HTTPS source URL, provider/dataset/record/hash, publication and receipt UTC times,
   optional economic-event time, impact and validity. Credentials/query/fragment-bearing
   URLs are rejected. Interpretation is separate from supplied confirmed fact data.
2. `feeds`: provider, categories/symbols, checked/valid times, coverage start/end, available
   flag and coverage reference. Readiness requires available current coverage across the
   current time and next 24 hours for every required category. A successful empty calendar
   with coverage is distinct from an unavailable calendar.

Latest known revisions supersede older records. Future revisions remain invisible;
expired newest revisions cannot resurrect old facts. Conflicting same-version statements,
impact/timing differences, unconfirmed facts and untrusted source hosts yield UNKNOWN risk.
The host allowlist includes official central-bank/statistical/regulatory hosts and Reuters;
it is operator-configurable and does not authenticate a supplied statement or digest.
Providers must retain original payloads and establish that declared hashes/coverage match
their source. The local JSON importer cannot independently verify the truth of a headline.

High/unknown-impact known events within ±30 minutes are prohibited by default. Outlook
validity is shortened before the next prohibited window begins. A missing, stale, failed
or future source never becomes an absence-of-risk assertion. No fabricated news is shipped.

## Verification and stage boundary

```powershell
.\.venv\Scripts\python.exe -m pytest tests/intelligence -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\mypy.exe
```

Tests use explicitly synthetic markets/news to verify indicators, known key levels,
structure reversals, sweeps, imbalances, regime transitions, DST/session periods, late data,
multi-timeframe conflicts, replay prefixes, forming bars, missing/conflicting/expired
fundamentals, Parquet generation selection and report writes. No actual broker/news data,
profitability result or Windows infrastructure test is claimed. Stage 3 cannot begin until
Stage 2 implementation and regression checks pass; no execution is authorized by this stage.
