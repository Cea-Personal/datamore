# Stage 8 completion

Implementation and local validation are complete. Remote transport, registration of a real
Codex MCP connection and activation of scheduled workflows remain operator setup/acceptance.
No Stage 9 work or LIVE capability was introduced.

## Functionality and files

- Five discoverable skills under `.agents/skills/`, each with validated frontmatter,
  concrete tools/inputs, workflow, evidence/error handling, outputs and permission limits.
- `src/codex_trading/ai/`: signed one-way projection publisher, authenticated read-only adapter,
  minimal stdio MCP, scoped ACL setup, durable read audits/rate limits, report generation and
  timezone-aware schedule definitions. No AI framework, OpenAI API key or network listener.
- Thirteen requested read tools; no execution, configuration, arbitrary SQL/path or unlock tool.
- `config/read-bridge.example.json`, `config/research-workflows.json`, five `workflows/` prompts
  and four report templates. JSON/Markdown, annotated price charts, equity/drawdown charts,
  session watchlists, available assurance summaries and performance/research reviews.
- Windows worker can publish only with an explicitly configured outbox and protected signing
  key. Research and execution credentials/configuration are separate. All five schedules
  are prepared but disabled. Stage 7 operations/runbooks and project documentation are updated.

## Validation actually executed

- Final regression suite: **602 passed, 18 Windows tests skipped**; **89%** combined coverage.
- Ruff and formatting passed; strict mypy passed for **90 source files**.
- All 13 read tools, authentication, role scopes, strict inputs, denied mutations, persistent
  rate limiting, audit failure, invalid signatures, missing/stale/future data, conflicting
  context and MCP framing were exercised offline.
- All five report workflows generated JSON/Markdown and source-based charts. DST tests
  include US transition dates and the period when US and London offsets differ.
- All five installed SKILL.md files passed the skill-creator validator. Codex read each skill
  and performed manual local dry runs using signed synthetic fixtures: COMPLETE for supplied
  inputs, BLOCKED after input removal. Generated 36 well-formed SVG charts across the five
  exercises. These are instruction-guided local rehearsals, not real scheduled app runs.
- Package sdist/wheel build, isolated installed-wheel checks, source/wheel equality and an
  authenticated installed-wheel MCP initialize/list/read exchange passed. The read server
  did not import MetaTrader5. Windows script syntax passed without executing deployment.

Synthetic manual artifacts are under ignored `research/output/stage8-manual-skill-checks/`;
their source/account data and commentary are explicitly marked as test fixtures. They are
not prices, account values, trading performance or evidence suitable for production approval.

## Safety findings and outstanding acceptance

LIVE remains rejected by settings, strategy authorization, assurance/risk and the native
account-mode boundary. Default strategy manifest remains six drafts, zero authorizations;
default risk configuration blocks new entries. Probabilities remain unestablished without
independent calibrated evidence. No strategy was activated or demonstrated profitable.

No broker connection/order/account switch, Telegram delivery, Hetzner deployment, scheduled
task registration or external automation activation occurred. Windows session/reboot/RDP,
native DEMO execution and real notification acceptance remain NOT RUN. Current strategy
versions approve market-next-open only; pending request support does not approve a strategy.

The local desktop needs an operator-provisioned signed snapshot transfer from Windows;
cloud tasks cannot access it implicitly. HMAC/ACLs do not protect against a compromised trusted
host administrator or key holder. No production secrets belong in the project or AI prompts.
Actual risk-adjusted returns, missed-opportunity profits and adequate calibrated probabilities
remain unavailable without suitable real data. Read tools return unavailable or partial
results rather than fabricate them.

Before operational activation: follow the Windows acceptance matrix, provide reviewed
current-version strategy evidence, broker costs/mappings/session anchors/calendar coverage,
configure the private read transfer, verify a manual real read-only Codex invocation, then
review/activate the desired read-only schedules. Stop at Stage 8.
