# Stage 8: controlled Codex intelligence

Five project skills live in `.agents/skills/`: `market-intelligence`, `technical-analysis`,
`strategy-research`, `portfolio-review`, `trading-review`. They use timestamped read tools and
write research reports/proposals. They do not authorize activation, risk overrides, broker
mutations, notifications or deployment. Skill instructions complement deterministic gates;
they are not an operating-system security boundary. Repository discovery follows
[OpenAI's skill locations](https://learn.chatgpt.com/docs/build-skills).

## Read boundary and actual task environment

This project is being developed in the local Codex desktop environment on macOS. MT5 runs
in a separate Windows session on Hetzner. A private Windows endpoint is not automatically
reachable from this task, and cloud tasks do not automatically have local files or network
access. No broker connection or public control endpoint is added for AI.

The minimal private MCP server is `codex_trading.ai.server`: JSON-RPC over local stdio,
launched as a child process by the local client. It reads **only an authenticated one-way
projection file**, never production SQLite or an MT5 execution adapter. It opens no socket.
The worker-side publisher can produce this file on Windows. A separately operator-configured
read-only SFTP/copy process must deliver it to the local `var/ai-inbox/snapshot.json`, using
atomic replacement. A local Windows Codex installation can read the outbox directly under
a separate monitoring identity. No transfer, SSH key, port, credentials or server path was
configured during development. Do not grant a research identity an interactive execution
shell merely to transport a snapshot.

An absent transfer produces unavailable data. Snapshot validity is at most 60 seconds;
quotes/account/positions have independent five-second validity, contexts their own expiry.
Copying or re-signing an old snapshot does not refresh dataset timestamps. This bridge
cannot supply an executable price. Broker execution always uses Stage 1 fresh reads.

The transport follows the [MCP stdio specification](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports)
and supports initialize, ping, tools/list and tools/call. Newline JSON only goes to stdout;
invalid requests return generic errors. Request lines are bounded to 32 KiB, snapshots to
16 MB by default and responses to 512 KB. No raw SDK or credential-bearing errors are exposed.

## Authentication, permissions and audit

`BridgeConfig` in `ai/models.py` fixes the input snapshot and separate audit path. Principals
have independent random tokens, SHA-256 token hashes and explicit tool allowlists. Authentication
uses a launch-time `CODEX_READ_TOKEN` checked with constant-time comparison. HMAC-SHA256 snapshot
authentication uses a different `CODEX_READ_SIGNING_KEY`; the worker publisher receives the same
signing key through protected `CODEX_TRADING_AI_READ__SIGNING_KEY`. These are monitoring secrets,
not broker credentials. Provision them out of band in protected credential storage; do not
copy values into source, prompts, MCP arguments, reports, logs or Git.

On Windows, set `read_snapshot` in the reviewed `WorkerConfig` to `var/ai-outbox/snapshot.json`
and configure the signing key locally. Without both, publishing is off. Give the transfer
identity read access only to this sanitized outbox. Give the Codex-side bridge process read
access to its protected key, mirrored snapshot and ACL file, plus write access only to its
own access audit. Keep execution state, credentials and writable production config inaccessible
to the research execution identity. Same-user administrators can inspect memory/alter files;
HMAC is not protection against compromise of a trusted key holder.

The example `config/read-bridge.example.json` contains no principals and denies access. With
independent secrets already supplied securely to the local process environment, create the ACL:

```sh
python -m codex_trading.ai.credentials --output var/read-bridge.json --snapshot var/ai-inbox/snapshot.json --scope all
python -m codex_trading.ai.credentials --output var/read-bridge.json --mcp-example
```

Use this project's virtual-environment Python (`.venv/bin/python` on macOS/Linux,
`.venv\Scripts\python.exe` on Windows). The first command creates a new file with the token
hash, never secret values, and refuses overwrite. `--scope market` is the default; `portfolio`
permits account/history/health, while `all` permits all 13 requested read tools. Separate
principals are preferable for different research roles. Revoke by removing the hash from
the protected ACL and restarting the bridge; rotate signing keys on both ends together.

The second command prints a TOML example with **actual executable/config/cwd paths from the
current environment**, an explicit tool allowlist and only secret variable names. Review it
and add it to the operator-owned local Codex MCP configuration. It does not modify Codex
settings. The app process must have the protected monitoring environment available; launching
from a different shell may require an operator-managed credential wrapper. The supported
fields are documented by [OpenAI's MCP configuration reference](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).
Never pass tokens through `--env KEY=value` in recorded commands.

Requests are validated with extra fields forbidden and bounded counts. Per-principal minute
limits persist across bridge restarts. Every read/denial commits method/argument hashes and
result status to a separate SQLite access audit before returning data. A failed audit means
no result. Input arguments cannot name files, SQL, accounts or arbitrary SDK methods.

| Tool | Approved projection |
|---|---|
| get_market_data | Current sourced quote or bounded OHLC series for one timeframe |
| get_market_context | Stage 2 synchronized outlook and fundamental coverage |
| get_key_levels | Active sourced level lifecycle records |
| get_market_structure | Confirmed swings and structure events by timeframe |
| get_liquidity_zones | Explicitly inferred zones, never verified order flow |
| get_market_regime | Deterministic regime/direction and policy hash |
| get_approved_strategies | Unexpired operator authorization and exact-version evidence |
| get_active_setups | Stage 3 candidates/rejections and available assurance summary |
| get_strategy_performance | Exact-version historical validation records |
| get_account_risk | Broker account, risk lock/peak, pending exposure and equity observations |
| get_open_positions | All normalized broker/shadow positions, including manual exposure |
| get_trade_history | Declared broker-deal coverage and scoped execution records |
| get_system_health | Expiring observed health; missing components remain UNKNOWN |

Market-scoped tools require `symbol` (`EURUSD`, `XAUUSD`, `BTCUSD`); only get_market_data accepts
`timeframe` (`M1/M5/M15/M30/H1/H4/D1/W1`). Published analysis currently includes D1/H4/H1/M15/M5;
other requested timeframes remain unavailable unless explicitly collected/published. `limit`
is a strict integer, 1–500. Portfolio tools reject an instrument selector. Unsupported or
stale data returns UNAVAILABLE with null data. `execution_permission` is always false.

## Reports, interpretation and limitations

`IntelligenceReport` separates raw sourced evidence, commentary, missing information and
non-executing conclusions. Report IDs bind content. JSON and Markdown are generated together;
market reports include Stage 2 annotated SVG candles/levels for each available timeframe.
Session watchlists retain event risks, session levels, scenarios, confirmation/invalidation
and compatible approved versions. Assurance summaries remain assurance results, not orders.
Portfolio reviews use equity/drawdown observations and source timestamps. Templates are in
`workflows/templates/`; prompts are in `workflows/`.

```sh
python -m codex_trading.ai.cli --config var/read-bridge.json --workflow daily-market-intelligence
python -m codex_trading.ai.cli --config var/read-bridge.json --workflow london-session-preparation
python -m codex_trading.ai.cli --config var/read-bridge.json --workflow new-york-session-preparation
python -m codex_trading.ai.cli --config var/read-bridge.json --workflow daily-trading-portfolio-review
python -m codex_trading.ai.cli --config var/read-bridge.json --workflow weekly-strategy-research
```

These commands create deterministic baseline reports under `research/output/ai-reports`.
Codex uses the corresponding skill to add evidence-linked commentary or a research proposal;
the report generator does not itself call an LLM or require an OpenAI API key. A zero exit
status means a report was generated, not that its evidence is complete: inspect COMPLETE,
PARTIAL or BLOCKED and `missing_information`.

Complete closed broker histories aggregate partial exits into one net outcome, including
commission, swap and fees. Incomplete/netting reversal histories are excluded and counted.
PAPER output is labeled simulation. Historical validation is separate from realized outcomes.
No missed-opportunity profit, Sharpe ratio, calibrated future win probability or unavailable
portfolio risk is invented. Cashflow-adjusted return series and sufficient observations are
needed for risk-adjusted performance. Existing exposure without a current quantified risk
record is flagged UNKNOWN; different lots are never treated as comparable monetary risk.

Controlled research may run the existing Stage 3 verifier against verified immutable history
with a predeclared chronological plan. Proposals remain separate from production, require
review and independent operator authorization, and cannot automatically activate a strategy.
No scikit-learn/model is introduced without adequate statistical evidence.

## Five prepared schedules and daylight saving

`config/research-workflows.json` defines five disabled schedule configurations and associated
prompts. These are prepared artifacts; no background Codex task was activated in development.

| Workflow | Market-local cadence |
|---|---|
| Daily market intelligence | Every day 06:00 UTC, including BTC weekends |
| London preparation | Weekdays 07:00 Europe/London |
| New York preparation | Weekdays 08:00 America/New_York |
| Daily portfolio/trading review | Every day 17:15 America/New_York |
| Weekly strategy research | Saturday 10:00 America/New_York |

```sh
python -m codex_trading.ai.cli --next-runs
```

`WorkflowSchedule.next_run` converts the actual date with IANA zoneinfo; tests cover US DST
and winter/summer offsets. Do not replace London/New York with a fixed UTC offset or assume
their transition weeks coincide. Python's locked tzdata dependency supports Windows.

To activate later, use the app's Scheduled controls with the corresponding prepared prompt,
skills and least-privilege read bridge. Verify the app's displayed timezone for each task;
if its scheduler cannot express that market timezone, use a local recurring dispatcher that
checks these IANA schedules, rather than a permanently fixed UTC conversion. Local scheduled
work requires the computer and app running with access to the mirror. Cloud work requires an
explicitly configured supported read connection/transfer; it cannot use this local stdio
process by assumption. These constraints follow [OpenAI's scheduled task documentation](https://learn.chatgpt.com/docs/automations?surface=app).

Scheduled prompts permit read tools and research output only. They cannot change production
files, activate strategies, reset locks, send broker orders or substitute for the deterministic
continuous worker. Failed sources/tools produce an auditable incomplete report.

## Validation

Run `python -m pytest tests/ai -q` and the full suite. Tests exercise all tools, authentication,
scopes, malformed/forbidden input, persistent rate limiting/audit, signatures, missing/stale
snapshots, dataset age, protocol framing, conflicting context, all five reports/charts,
partial trade accounting and DST transitions. Skill frontmatter is checked with the bundled
skill-creator validator. Manual local skill dry runs use explicitly synthetic signed data;
they establish behavior, not broker performance or a real scheduled/remote integration.
Actual Windows-to-desktop transport and unattended Codex scheduled runs remain NOT RUN.
