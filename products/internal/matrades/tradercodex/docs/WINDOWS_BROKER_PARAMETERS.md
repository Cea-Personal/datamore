# Establish spread limits, candle anchors and costs from broker evidence

These are separate inputs. Observing a contract does not establish a safe spread cap,
complete candle coverage, commissions or profitable trading. Keep PAPER mode and
entry protection active while collecting evidence. No setup report changes a setting
or submits a broker order.

## Collect a read-only report

Copy `codex-mt5-setup-inspector.zip` into the existing Windows project root. Keep the
worker stopped and the intended MT5 terminal open. The patch preserves the gold and
Bitcoin mapping fixes and adds a report module using the same guarded MT5 adapter.
It also corrects worker candle alignment across seasonal broker offsets.

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
Expand-Archive -LiteralPath '.\codex-mt5-setup-inspector.zip' -DestinationPath '.' -Force
$env:PYTHONPATH = (Resolve-Path '.\src').Path
.\.venv\Scripts\python.exe -m pytest -m 'not integration and not calendar_integration' -q
```

Once those checks pass, take a quick observation:

```powershell
.\.venv\Scripts\python.exe -m codex_trading.mt5.setup_observation --env-file .env.windows
```

The command prints the actual report filename under `var/setup-observations/`.
Each run uses a new UTC timestamp and suffix. It reads each symbol's specification,
raw swap/margin metadata, up to 12 timeframe intervals of closed candles for
D1/H4/H1/M15/M5, and fresh bid/ask data. Current configured history/freshness/session
checks remain active. It does not clear invalid anchors or substitute cached prices.
Failed requests are recorded by fixed error category; missing data stays unavailable.

The report omits login, server name, account hashes, balances, equity and credentials.
Only broker name and account currency identify the source scope at this stage; keep
the full local environment/account binding separately. No public-source request,
Telegram delivery, process registration or account switch occurs.

For more spread observations during an intended trading session:

```powershell
.\.venv\Scripts\python.exe -m codex_trading.mt5.setup_observation --env-file .env.windows --samples 180 --interval-seconds 5
```

This takes roughly 15 minutes plus broker request time. Sampling bounds are 1–720
rounds, 1–60 seconds between rounds, and at most 3600 seconds of configured sampling
time; request latency is additional. The command is independent of the trading
worker. Repeat in different intended sessions and market conditions; one short
sample is insufficient to establish policy. Reports are observations, not CurrentCosts
records or automatically discovered production inputs.

## 1. Instrument-specific maximum spread points

The project's actual calculation is:

```text
calculated spread points = (ask - bid) / specification.point
```

`point` and `tick_size` are separate broker properties. Do not substitute pips,
price currency or tick size for point. See the
[MetaQuotes symbol properties](https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants).

The assurance engine requires both the calculated spread and broker-reported spread
to stay within the instrument's cap. The inspector records their maximum as
`guard_points`, with the observed UTC time and point specification. It summarizes
accepted samples using median, p95 and maximum; stale/failed quotes are errors,
not zero spreads. It reports distinct tick timestamps because repeated samples
are not independent observations.

Choose an operator policy for each instrument using representative session data
and the strategy's validated transaction-cost envelope. Percentiles describe the
sample; p95 is not an automatically approved ceiling. A cap must not permit spreads
beyond the evidence supporting the strategy. Large spreads remain a reason to
skip trading, not a reason to raise the cap. One earlier XAUUSD observation reported
32 broker points and a 0.32 price spread; that single quote is not a recommended cap.

After review, put the three numeric caps under `max_spread_points` in
`config/assurance.json`, keyed by `EURUSD`, `XAUUSD`, `BTCUSD`. Keep them unset until
actual values are justified. Validate the edited policy locally without MT5:

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; from codex_trading.assurance.models import AssurancePolicy; p=AssurancePolicy.model_validate_json(Path('config/assurance.json').read_text()); print(p.max_spread_points)"
```

Schema validity is not evidence that chosen caps are economically sound. The
separate adapter `MAX_SPREAD_BPS` setting is in basis points and is not the same map.

## 2. Broker-verified candle anchors

An anchor is an actual candle opening timestamp that defines a timeframe's grid.
It is not the Windows startup time or necessarily UTC midnight. The inspector's
`frames` sections show both normalized UTC openings and broker wall-clock openings
for closed candles. Its common-anchor candidates require at least three observed
closed candles per instrument/timeframe and matching grid phases across all three.

In MT5, open each instrument's chart, select the corresponding D1/H4/H1/M15/M5
timeframe and compare closed-bar opening times with the report. The Data Window
(Ctrl+D) can display the selected bar's time. Retain the matching observations and
verify the broker time/DST rule with the actual broker. Broker wall-clock timestamps
must be converted using the verified time basis; do not simply label them UTC.

The existing `BAR_ANCHORS` setting is global per timeframe, shared by all symbols.
If the report says `MISSING_OR_DIFFERENT_GRIDS`, it provides no candidate. Do not
force EURUSD's grid onto a different gold/Bitcoin grid; investigate missing data or
extend the configuration model separately if the broker truly has different grids.
`CONSISTENT_IN_OBSERVED_WINDOW` is still not broker verification or proof of year-round
behavior. The report deliberately leaves `broker_verified: false` until operator review.

Once confirmed, save one compact JSON map of the five actual UTC timestamps under
`CODEX_TRADING_MT5__READ_ONLY__BAR_ANCHORS` in `.env.windows`. Do not use invented example
dates. The report's `candidate_utc` fields supply proposed values for comparison,
not automatic approval. Validate the loaded map without printing other settings:

```powershell
.\.venv\Scripts\python.exe -c "from codex_trading.config import Settings; s=Settings(_env_file='.env.windows'); print({k.value:v.isoformat() for k,v in s.mt5.read_only.bar_anchors.items()})"
```

Re-run the 16 read-only integration tests after configuring the verified map. A
verified broker session schedule is still required for complete coverage; anchors
alone do not establish that a missing bar occurred during an open session.

The patched worker now floors scan boundaries on the same source-time grid used by
history validation. A summer anchor therefore does not force the wrong fixed UTC
midnight after a winter offset change. Ambiguous/nonexistent source times still
fail closed. This fixes grid arithmetic; it does not establish that Europe/Helsinki
is the actual broker's correct year-round timezone policy.

## 3. Independently verified costs

| Input | Evidence and handling |
|---|---|
| Contract, point, tick size/value, volume bounds | Read the report's actual specifications per symbol. Observed gold contract size was 100; Bitcoin's was 1. Preserve broker labels and currency. |
| Spread | Timestamped point/price observations, historical candle spreads where available, and the tested cost envelope. |
| Commission | The actual account type's broker fee schedule and existing deal records if available. Establish per-side/per-lot versus notional-bps units. Unknown is not zero. |
| Swap/overnight charges | Broker long/short rates, `swap_mode`, currency/units, charging weekdays and rollover timezone/hour. Raw rates cannot always be copied as USD per lot. |
| Slippage | Requested-versus-filled execution records when available; otherwise an explicitly labeled conservative research assumption. Read-only quotes cannot prove realized slippage. |
| Margin | Broker calculation API for the intended symbol/side/volume; margin is required collateral, not a transaction fee. |

Existing deals expose commission, fee and swap fields, but an empty history does not
prove a zero-charge account. Do not place test orders solely to populate fee data.
Demo charges may differ from real-account terms. See
[MetaQuotes deal properties](https://www.mql5.com/en/docs/constants/tradingconstants/dealproperties).

MT5 rollover weekdays use Sunday=0, whereas this project's `triple_swap_weekday`
uses Monday=0. Convert a verified raw weekday with `(mt5_day + 6) % 7`; do not copy
the integer blindly. Obtain the actual rollover timezone/hour and supported weekdays
from broker terms. A synthetic New York rollover in an example is not verification.

The adapter's `calculate_profit` and `calculate_margin` use official read-only
broker calculation APIs. Profit calculations return account-currency price P&L;
they are not proof of complete commission/swap/slippage costs. See
[MetaQuotes order_calc_profit](https://www.mql5.com/en/docs/python_metatrader5/mt5ordercalcprofit_py).

Research uses an instrument-specific `ExecutionCosts` document. Runtime
`worker.costs` points to a `CurrentCosts` envelope containing that document plus
matching account/server references, broker symbol and observation/expiry times.
The example is synthetic. Keep `verified: false` until its inputs have evidence;
renew timestamps only when actual cost terms have been rechecked. Use consistent
account-currency per-lot assumptions in portfolio policy, accounting for what the
bid/ask P&L path already includes so spread is not counted twice.

The inspector intentionally leaves fee verification false and does not produce an
approved spread cap, production anchor map, strategy authorization or CurrentCosts
record. Share the generated observation report and public account-type fee terms
for review; never share `.env.windows` or credentials.

## Development verification

877 offline tests passed, with 21 external integration cases deselected. Ruff lint
and formatting passed; strict mypy passed for 101 source files. New tests cover
read-only output, conflicting grids, stale quotes, changing point specifications,
missing instruments, raw swap units remaining unapproved, request bounds, unchanged
configuration files, and actual worker scan boundaries after seasonal offsets change.
Existing pipeline test doubles now declare the same UTC time-basis contract as the
real adapter; their assertions and entry gates were not weakened. No actual MT5,
broker fee validation, Windows acceptance, trading or deployment was run by the
development host for this patch.
