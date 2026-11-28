# Stage 5 completion

- Implemented broker-reconciled portfolio limits, equity-based sizing, drawdown tiers,
  cashflow-adjusted high-water marks, exposure/stress checks, persistent locks and atomic
  concurrent risk reservations. Default configuration denies entries.
- Added `src/codex_trading/portfolio/`, `tests/portfolio/`, `config/portfolio.json`,
  `docs/STAGE_5_PORTFOLIO_RISK.md`; extended the existing MT5 read boundary with profit/margin
  calculations, updated AGENTS and made shared test fixtures importable.
- Executed full pytest: **491 passed, 16 Windows tests skipped**. Ruff, format check and
  strict mypy passed (65 source files). Twenty-five new risk tests use synthetic broker data.
- No real broker calculation, order, account change, Telegram delivery or deployment occurred.
- Limits: no past unobserved equity peak can be reconstructed; initial tracking begins now.
  MT5 snapshots are not atomic; double-read changes fail closed. Conservative stress scenarios
  are not gap guarantees. Windows acceptance is still required.
- Stage 6 prerequisite satisfied locally: portfolio gate commits decisions and budgets before
  execution. Stage 6 must verify fresh state, maintain idempotence and reconcile ambiguous orders.
