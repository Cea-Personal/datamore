# Stage 5: portfolio capital protection

`portfolio.engine.PortfolioRiskEngine` consumes a persisted Stage 4 assurance report,
`BrokerBook`, and the exact broker specification. A successful result is a short-lived
`RESERVED` risk budget, not permission to bypass execution checks. LIVE is rejected.
The original `components/risk.py` remains a legacy scaffold; the continuous worker uses
this new broker-based engine.

`portfolio.broker.collect_book` reuses Stage 1, double-reading positions, pending orders
and account identity. MT5 has no atomic snapshot; changes during collection block entry.
Manual positions and orders count. Missing stops, unrecognized instruments, incomplete
weekly deal history, stale snapshots or failed account-currency profit/margin calculations
block entry. Read-only `order_calc_profit` and `order_calc_margin` were added to the
existing adapter; no second market-data adapter was introduced.

Sizing uses current equity, broker-calculated loss to the approved stop, explicit round-trip
cost per lot in account currency, broker lot increments, free margin and utilization limits.
Volumes round down. Stops are not widened. The provisional default tiers are 0.25%, 0.15%,
0.10%, zero at 0%, 2%, 4%, 6% drawdown. These are maximum budgets, not performance claims.
Account/server hashes and currency must be explicitly configured in `config/portfolio.json`;
the default kill switch and missing cost configuration prevent approval.

`RiskStore` uses a separate local SQLite database with WAL/FULL durability. Decisions and
broker snapshots are persisted. `BEGIN IMMEDIATE` serializes sizing and reservations.
Unknown submissions retain reservations indefinitely. Broker-visible tickets or a documented
definitive no-fill broker rejection release dispatched reservations; unused reservations need
explicit proof of non-submission. Pending orders also reserve future margin conservatively. Signal
reuse remains blocked after release. Exact policy hashes are pinned to account state;
changing a file cannot clear a lockout. An emergency disable also survives initialization.
No runtime unlock endpoint exists. Offline operator recovery must reconcile broker state,
back up the database and document the reason before replacing reviewed state/configuration.

The adjusted equity high-water mark adds deposits/withdrawals once per broker deal ticket.
Unexplained balance changes block state advancement until deal history reconciles; delayed
withdrawal records therefore do not silently create a false drawdown or erase a true one.
Initialization begins tracking at current equity; it cannot reconstruct an earlier unobserved
peak. A restart history gap blocks entry and requires a longer broker-history collection.
Daily/weekly P&L is trade-deal net P&L plus all current floating P&L (conservative for positions
carried across boundaries). Credit/correction deal types require investigation. Group exposure
uses conservative absolute USD macro risk without assumed hedge offsets. Stress moves are
explicit scenarios, not statistical forecasts. Gaps can exceed stop-loss budgets.

Kill switches and lockouts generate pending-entry cancellation intents, never automatic
liquidation. Stage 6 must verify ownership and account mode before applying any intent.
Separate accounts require separate policy/store/worker scopes; only one is configured initially.

Run `.venv/bin/python -m pytest tests/portfolio -q` from the project root. All fixtures are
synthetic. No Windows broker, account values, API calculations or execution were exercised.
