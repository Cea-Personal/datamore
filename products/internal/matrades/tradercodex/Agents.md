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

OPERATOR OUTCOME CLARIFICATION — 2026-10-24

- Codex owns strategy hypothesis generation, deterministic rule implementation,
  historical verification and improvement research. Do not ask the operator to
  supply a strategy as a prerequisite for completing this project.
- Retain EURUSD, XAUUSD and BTCUSD. Reducing the initial instrument set or replacing
  the existing architecture is not the default response to setup difficulties.
- The intended workflow is research -> exact-version validation -> continuous
  scanning of all three instruments -> assurance and portfolio risk -> notification
  of a qualifying setup -> permitted execution -> predefined position management.
- The operator wants opportunities evaluated every trading day. Measure frequency
  in real validation results; do not implement a daily trade quota or force entries.
- Keep routine diagnostics in recorded reports. Aim for concise operator updates
  about qualifying setups, trade events and actionable operational problems.
- Separate software test results from strategy validation and actual deployment
  acceptance. The shipped DRAFT registry is not a set of validated strategies.
- Preserve the existing PAPER/DEMO permissions, exact-version operator approval,
  hard risk limits and LIVE prohibition. This clarification does not activate any
  strategy, change execution mode or authorize broker operations during development.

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

CURRENT STAGE: READ-ONLY CODEX INTELLIGENCE (OPERATOR'S STAGE 8)
- Work only inside this project; Matrades remains untouched.
- Implement Windows-local read-only MT5 data access and opt-in integration tests.
- Local development uses mocks; actual Windows terminal tests require explicit configuration.
- Do not perform broker mutations, login/account-switching, Telegram delivery or deployment
  during development. Use mocked integrations and PAPER execution.
- Implement and test each requested stage before beginning the next requested stage.
- Stage 2 uses closed candles and point-in-time sourced evidence; missing inputs stay unavailable.
- LIVE execution remains disabled in code. Stage 6 may implement explicitly guarded DEMO
  execution; actual broker acceptance remains a separately configured operator test.
- Production strategy approval is an operator action. Research output
  must never be discovered or activated automatically by the runtime.
- Stage 4 independently checks exact-version evidence, deterministic setups,
  conditional support, expected net outcomes and fresh execution inputs.
- Persist every assurance result. No result grants execution or portfolio approval.
- Unestablished probabilities remain PROBABILITY_NOT_ESTABLISHED; no arbitrary scores.
- The operator authorized Stages 5 through 8. Complete and test each stage before starting
  the next. Stop after Stage 8. Never activate research strategies automatically.
- Stages 5–8 have component implementations and passing mocked tests, but the intended
  autonomous trading outcome is incomplete. The 2026-10-24 audit identifies execution,
  data/research intake, source, notification and startup defects/gaps that remain open.
  Use docs/IMPLEMENTATION_AUDIT_2026-10-24.md for current readiness and repair acceptance;
  earlier completion reports record component work, not operating acceptance.
  Remain at Stage 8. Do not progress to Stage 9, activate strategies or enable LIVE.
- The 24 October engineering follow-up is docs/IMPLEMENTATION_REPAIRS_2026-10-24.md.
  Normal execution consumes prepared analysis from a separate read-only input process.
  Preserve entry suspension on reconciliation failure. Positively established PAPER
  settlements may recover atomically; DEMO management requires matching broker evidence.
  Historical research handoff uses Export-ResearchData.ps1 and the controlled offline
  archive importer. It does not establish continuous remote access or trading readiness.
  Real historical coverage, date-valid sessions/costs, missing publisher categories,
  strategy validation and Windows operating acceptance remain evidence-dependent work.
- The Forex Factory supplement reuses the supplied export only as source reference.
  Never import or run Matrades. Calendar collection stays opt-in; preserve source
  receipt timestamps, unknown coverage and retrospective backfill labels. Calendar
  availability never grants wider news coverage. Real Windows/source acceptance
  and activation remain operator actions; see docs/FOREX_FACTORY_INTEGRATION.md.
- The operator authorized public source retrieval and conversion of supplied Octa
  evidence into PAPER configuration. Use Initialize-PaperTrading.ps1 and
  Start-PaperTrading.ps1 for protected observation; preserve existing environment,
  account settings, risk locks and strategy approvals. Public source acceptance
  on the development host is distinct from Windows/MT5 deployment acceptance.
- Public news collection runs separately from the protective worker. Calendar
  coverage, news freshness and unavailable categories remain separate. Finance
  plugins provide read-only research evidence, never executable broker prices or
  authority to change strategies/risk. See docs/FINANCE_DATA_SOURCES.md.
