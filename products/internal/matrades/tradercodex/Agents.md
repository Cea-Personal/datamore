PROJECT: CODEX TRADING

MISSION
Build an AI-assisted, autonomous trading system that
maximizes long-term risk-adjusted profitability while
prioritizing preservation of trading capital.

SUPPORTED INSTRUMENTS
- EURUSD
- XAUUSD
- BTCUSD

EXISTING INFRASTRUCTURE
- MetaTrader 5 is installed on a Hetzner Windows server.
- Matrades is a separate, paused project.
- Do not modify, start, stop, or depend on Matrades.

ARCHITECTURAL RULES

1. Codex handles research, analysis, strategy development,
   testing, reporting, and improvement proposals.

2. Deterministic Python services handle continuous market
   monitoring, approved signals, risk checks, execution,
   and protective position management.

3. The trading engine must operate when Codex is unavailable.

4. Market observations must be sourced, timestamped,
   and reproducible.

5. Never fabricate prices, economic events, trading signals,
   backtest results, or win probabilities.

6. Do not assume a familiar trading strategy is profitable.

7. Use historical evidence and forward testing to establish
   strategy performance.

8. Prioritize positive expectancy after transaction costs,
   acceptable drawdown, and stable performance.

9. A 55–60% win rate with suitable reward/risk is an
   aspirational research objective, not a guaranteed result
   or automatic acceptance criterion.

10. No trade may bypass the Trade Assurance Engine
    or Portfolio Risk Engine.

11. A missing or invalid critical input means NO TRADE.

12. Each strategy must specify objective entry, stop,
    target, exit, expiration, and invalidation rules.

13. Experimental strategies must never be deployed
    automatically.

14. All trading begins in PAPER or DEMO mode.

15. LIVE trading remains disabled until explicit operator
    authorization and documented validation.

16. AI agents must not directly override risk limits,
    enable live mode, or submit unrestricted live orders.

17. Broker credentials must never appear in source code,
    logs, prompts, reports, or version control.

18. Every trade decision must be auditable.

19. Use UTC internally and convert to market-specific
    time zones for trading-session logic.

20. Keep implementation simple and modular.

DEVELOPMENT RULES

- Implement working code, not just design documents.
- Write automated tests for critical logic.
- Run available tests after every stage.
- Do not silently weaken failing tests.
- Preserve working functionality.
- Document configuration and operational requirements.
- Report assumptions, limitations, and unresolved risks.
- Stop at the requested stage.
- Do not automatically begin the next stage.

STAGE COMPLETION REPORT

At the end of each stage, report:
- Implemented functionality
- Files changed
- Tests executed and results
- Real versus mocked integrations
- Security and safety findings
- Outstanding limitations
- Steps required before the next stage