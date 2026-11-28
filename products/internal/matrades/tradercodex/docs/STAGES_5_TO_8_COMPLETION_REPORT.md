# Codex Trading: Stages 5–8 implementation and acceptance status

The four stages were implemented in order, with the complete available test suite passing
before work began on the next stage. Later hardening changes were verified against the full
regression suite. Code/configuration, tests, skills and runbooks are saved in this project.
Matrades remains untouched. No live execution is available.

| Stage | Delivered | Stage-boundary local tests |
|---|---|---|
| 5 | Broker-based portfolio sizing, exposure, drawdown, cashflow reconciliation, persistent locks and atomic reservations | 491 passed, 16 skipped |
| 6 | Continuous scanner, mandatory assurance/risk gates, order lifecycle, PAPER simulation, guarded DEMO transport and position management | 522 passed, 18 skipped |
| 7 | Windows deployment/supervision, locks, graceful shutdown, health, redacted Telegram queue and backup/recovery | 534 passed, 18 skipped |
| 8 and final regression | Five Codex skills, 13 controlled read tools, signed projections, reports/charts and prepared schedules | **602 passed, 18 skipped** |

Final verification: **89% combined statement/branch coverage**, Ruff passed, formatting
passed (177 files), strict mypy passed (90 source files), locked dependency synchronization
passed, sdist/wheel build passed and isolated installed-wheel checks passed. Every packaged
Python file matched the source checkout. Installed MCP stdio initialize/list/read succeeded
using synthetic authenticated data; the read server did not load the native MT5 SDK.
All Windows PowerShell scripts parsed successfully; no deployment action was executed.

## Main changes and safeguards

- `src/codex_trading/portfolio/`, `config/portfolio.json`, `tests/portfolio/`: broker-confirmed
  account/positions/pending/deal reconciliation, account-currency profit/margin calculations,
  current-equity sizing, defensive tiers, cashflow-adjusted peak, pending margin, concentration,
  correlation/stress budgets, durable risk reservations and persistent emergency lockout.
- `src/codex_trading/execution/`, `config/worker.json`, `tests/execution/`: fixed candle-close
  pipeline reusing Stages 1–4; exact version/mode/configuration checks, atomic signal claims,
  persisted submission intent, UNKNOWN reconciliation, partial-fill handling, broker protection,
  deterministic exits/trailing/partial closes, account leases and separate PAPER/DEMO journals.
- `src/codex_trading/operations/`, `scripts/windows/`, `tests/operations/`: interactive-session
  deployment/task scripts, bounded crash supervision/watchdog, per-account OS locks, graceful
  stop, rotating redacted logs, expiring health, durable opt-in notifications, WAL-safe backups,
  retention and hash-verified restore with emergency disable.
- `src/codex_trading/ai/`, `.agents/skills/`, `workflows/`, `tests/ai/`: one-way signed read
  projections, scoped authentication, strict tools, persistent rate/access audit, evidence-first
  JSON/Markdown reports and charts, five skills and five disabled market-timezone schedules.
- Extended the existing Stage 1 MT5 adapter with read-only profit/margin calculations and
  normalized broker comments for reconciliation; added no duplicate market-data adapter.
- Updated AGENTS, README, architecture, milestones, environment example, entry points and CI
  smoke/syntax checks. Legacy foundation interfaces remain compatible; the continuous worker
  uses the independent Stage 4–6 gates.

Final regression includes delayed withdrawal/deal-history reconciliation, concurrent approvals
and submissions, definitive broker rejection versus unknown outcomes, real-account mode denial,
stale prices, operator-config changes, mixed-mode state denial, broker-close notifications,
worker crashes, missing first heartbeat, source tampering and unavailable tools. The actual
Stage 3–6 pipeline executes a synthetic approved candidate exactly once through PAPER; an
unready actual analysis does not force a setup. Existing tests were preserved, not weakened.

## Real versus simulated integrations

Real local work: Python code, SQLite transactions/WAL backups/restores, Parquet/report code,
package build/install, JSON-RPC stdio process exchange, PowerShell syntax parsing, skill
validation and instruction-guided synthetic report dry runs.

Mocked/synthetic: market/account observations, strategy evidence, MT5 profit/margin/execute
responses, demo failures, process crash/watchdog cases and notification delivery failures.
No source or test fixture establishes actual trading profitability.

**Not run:** the 16 existing Windows terminal tests and two new opt-in demo readiness/protection
checks; real DEMO entry/fill/SL/TP/management acceptance; RDP disconnect, reboot, MT5/network
restart, actual Telegram delivery, Hetzner deployment, Windows-to-Codex data transfer and
real scheduled Codex runs. No broker credentials were requested or exposed. No orders were
placed, changed or closed; no terminal account was switched; no service/task was installed.

## Remaining operational limits

Default configuration is PAPER, unbound/unapproved and entry-disabled. LIVE is rejected in
code and cannot be enabled through a prompt, strategy file or schedule. The six shipped
strategies remain DRAFT with zero authorizations. Current-version empirical evidence and
operator approval are required before even guarded DEMO entries.

Current strategy rules approve market-next-open; the pending-order builder is not a pending
strategy approval. PAPER uses observed quotes and explicit conservative per-lot costs; it
does not establish order-book queue behavior or real broker fills. Gaps can exceed stops.
Unknown execution/management state remains blocked until reliable reconciliation/operator
resolution; it is never blindly retried. No emergency mass liquidation policy is enabled.

Equity tracking begins at the first observed state; earlier unobserved peaks cannot be
reconstructed. Broker history and balance movements must reconcile. Conservative snapshot
checks can reject rapidly changing markets. Runtime financial/audit history is retained;
monitor disk growth and validate archiving/capacity under actual server load. Backup retention
and log rotation do not authorize deleting unresolved orders, risk locks or audit evidence.

MT5 requires an explicitly verified interactive Windows session. After reboot, operation
awaits secure operator sign-in; no insecure automatic login is configured. This is not a
claim that a system is already running unattended on Hetzner. The read-only AI bridge also
requires explicit private snapshot delivery to the actual Codex host. Cloud reachability is
not assumed. Prepared research schedules remain disabled.

## Operator handoff

1. Use [Windows operations](WINDOWS_OPERATIONS_RUNBOOK.md) and the existing
   [16-test MT5 guide](WINDOWS_MT5_INTEGRATION_TESTING.md) to configure and verify the actual host.
2. Review [portfolio risk](STAGE_5_PORTFOLIO_RISK.md) and [execution](STAGE_6_EXECUTION.md),
   provide broker-verified inputs, then complete PAPER and separately approved DEMO acceptance.
3. Use [the Codex integration guide](STAGE_8_CODEX_INTELLIGENCE.md) to provision the signed
   read bridge, inspect its permissions and activate only reviewed read-only workflows.
4. Keep LIVE disabled. Stage 9 has not been started.

Individual reports: [Stage 5](STAGE_5_COMPLETION_REPORT.md),
[Stage 6](STAGE_6_COMPLETION_REPORT.md), [Stage 7](STAGE_7_COMPLETION_REPORT.md),
[Stage 8](STAGE_8_COMPLETION_REPORT.md).
