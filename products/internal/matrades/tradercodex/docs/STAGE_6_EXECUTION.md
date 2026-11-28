# Stage 6: continuous PAPER and constrained DEMO worker

`codex-worker --config config/worker.json --env-file <operator environment file>` runs the
independent candle-close pipeline. The environment and worker mode must agree. This is a
local Windows command, not a Codex schedule. Default configuration is PAPER, unbound to
an account, with no approvals and the portfolio kill switch on: startup cannot trade.
`python -m codex_trading.execution.worker --check` checks files without connecting.

The worker incrementally synchronizes the Stage 1 Parquet archive, analyzes closed
D1/H4/H1/M15/M5 candles using Stage 2, selects exact operator-approved Stage 3 versions,
persists Stage 4 assurance, obtains a Stage 5 risk reservation and submits at most once.
All three instruments are scanned on M15 boundaries; protective management runs every
poll. Broker-verified bar anchors, schedules, symbol mapping, current cost files and
timestamp-valid fundamental coverage remain mandatory. Missing data blocks entries.

SQLite `execution.sqlite3` persists order states, every transition/submission intent,
management attempts, account worker leases, component status and activation manifest.
`portfolio.sqlite3` and `assurance.sqlite3` retain their own independent audit scopes.
SUBMITTING is committed before submission. UNKNOWN is never automatically resubmitted.
Reconciliation checks broker orders/deals/positions using exact tickets, stable position
identifiers, strategy token, symbol and magic. Missing or ambiguous broker evidence blocks
new scanning. Partial fills retain protection and residual risk; this implementation does
not chase unfilled quantity. A separate persistent account risk lock requires operator review.

PAPER creates virtual positions only. Its shadow account includes broker positions and
virtual exposures and realized/floating P&L. Fills use observed bid/ask and configured
account-currency round-trip costs. Protective exits use the next observed executable quote,
so gaps can lose more than stop risk. PAPER does not model order-book queue position or
prove broker execution quality. It cannot call the native submission transport.

DEMO needs `execution.mode=DEMO`, `demo_enabled=true`, pinned account/server hashes, matching
environment, explicitly authorized DEMO strategies, reliable current-version evidence,
fresh assurance and risk approval. The native transport independently checks the SDK's
account trade mode is DEMO and terminal API trading is enabled before each check/submission.
REAL, CONTEST, UNKNOWN and LIVE fail closed. It never logs in or switches accounts. Netting
accounts reject duplicated instrument exposure; changed ownership or broker protection
suspends trading. Hedging positions use their own tickets. No unrestricted mutation tool is
exposed to research.

The native request builder supports market, limit, stop and stop-limit requests with
protective brackets and specified expiration. The six currently implemented strategy
versions only approve MARKET_NEXT_OPEN entries; pending orders remain unavailable to
strategy execution until a separately reviewed deterministic pending-entry strategy exists.
PAPER and DEMO use separate state roots. Startup rejects a journal from a different account
or execution mode; simulated P&L must never become broker-confirmed DEMO account state.
FOK/IOC are chosen only from broker flags; unsupported configurations fail rather than
guessing. Price or financial state changes between risk review and submission reject the
attempt. This deliberately conservative initial implementation may reject many fast markets.

Position management follows the frozen strategy parameters: broker SL/TP, tighten-only
ATR trailing from closed observations, optional partial exit, holding limit and confirmed
opposite higher-timeframe invalidation. It never widens stops or improvises targets.
Ambiguous or failed management results are persisted and lock entries, with no blind retry.
Risk cancellation intents are subject to executor ownership checks; manual trades are
counted but are never automatically changed. Existing positions are not mass-liquidated.

## Verification

Offline: `python -m pytest tests/execution tests/portfolio -q`; full suite remains required.
The separate native readiness/protection checks are read-only and require all of:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/integration/test_demo_acceptance.py -q --mt5-integration --mt5-demo-acceptance --mt5-env-file $EnvFile --demo-worker-config $WorkerConfig
```

`$EnvFile` and `$WorkerConfig` must name existing operator-owned files. These checks refuse
a real account. They do not manufacture approvals or place a test trade; protection checking
skips if no worker demo position exists. Before unattended DEMO, the operator must observe
an approved strategy's demo entry, attached broker SL/TP, partial/expiry management, process
restart reconciliation and account isolation. Those real execution tests were not run here.
LIVE has no enabling flag or implementation.

Native request semantics follow [MetaQuotes order_send](https://www.mql5.com/en/docs/python_metatrader5/mt5ordersend_py)
and [order properties](https://www.mql5.com/en/docs/constants/tradingconstants/orderproperties).
