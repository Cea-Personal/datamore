# Earlier foundation configuration reference

For current Stages 5–8 operation use [the Windows runbook](WINDOWS_OPERATIONS_RUNBOOK.md)
and [the AI integration guide](STAGE_8_CODEX_INTELLIGENCE.md). The historical foundation
commands and settings below remain for compatibility; descriptions of future execution
or absent operational adapters refer to that earlier foundation only.

No service is deployed in this stage. These instructions describe offline operation and
explicit Windows read-only diagnostics; see [MT5 setup](mt5-windows.md). Do not change, stop, start,
or reuse Matrades services, environment files, databases, accounts or task names.

## Runtime requirements

- CPython 3.12; Windows x86-64 for the optional official MT5 integration. Local development
  can use CPython 3.12 on macOS/Linux. `.python-version` and pyproject constrain this choice.
- A project-local virtual environment. `uv.lock` is committed and CI uses `--locked`.
  `uv sync --locked --all-extras` installs the pinned MT5 package only on Windows AMD64.
  Installation alone never initializes MT5. Research dependencies are optional in operation.
- SQLite and Parquet on a local disk owned by this project. No shared network SQLite file,
  separate database server, Redis, Kafka, containers or Kubernetes are required.
- Run commands from the project root: relative storage/config paths resolve from the
  working directory. A future scheduled task must set that directory explicitly.

`ta` is the chosen pandas/NumPy-based equivalent to TA-Lib, avoiding a separate native
TA-Lib installation. It is used for indicators only. `backtesting.py` is a research extra;
it is not the production executor and is not treated as proof of realistic MT5 fills.
See its [documented cost and order semantics](https://kernc.github.io/backtesting.py/doc/backtesting/backtesting.html)
before research: spread and commission are distinct; commission applies at entry and exit.
MT5 lots/contract sizes and fractional BTC sizing require an explicit validated mapping.

## Configuration

Settings use Pydantic Settings with prefix `CODEX_TRADING_` and nested separator `__`.
See `.env.example` for a complete safe starting point. Explicit constructor values have
highest priority, then environment, an explicitly supplied dotenv file, and defaults.
There is no implicit dotenv loading. `.env*`, runtime state, Parquet and logs are ignored
by Git; `.env.example` contains blanks only.

| Setting | Default / meaning |
|---|---|
| `MODE` | `PAPER`; `LIVE` is rejected; all order execution remains disabled |
| `PRODUCTION_CONFIG` | `config/production.toml`; required existing valid operator manifest |
| `RESEARCH_ROOT` | `research/output`; never used to discover strategies |
| `STORAGE__SQLITE_PATH` | `var/journal.sqlite3`; created only by explicit initialization |
| `STORAGE__PARQUET_ROOT` | `var/market`; archive directories are immutable by API |
| `RISK__MAX_TRADE_RISK` | `0.0025` = 0.25% of current equity including estimated costs |
| `RISK__MAX_TOTAL_RISK` | `0.01` = 1% of equity including open/pending/candidate loss |
| `RISK__MAX_DAILY_LOSS` | `0.02` = 2% of current equity; rejects at boundary including candidate loss |
| `RISK__MAX_DRAWDOWN` | `0.05` = 5% of supplied peak equity; includes candidate loss |
| `RISK__MAX_OPEN_POSITIONS` | `3`; pending-order count limits remain future work |
| `RISK__MAX_SPREAD_BPS` | `{}`; no instrument can pass without an explicit limit |
| `RISK__QUOTE_MAX_AGE_SECONDS` | `5`; fresh observed and received timestamps required |
| `RISK__ANALYSIS_MAX_AGE_SECONDS` | `300`; analysis readiness also has explicit expiration |
| `RISK__PORTFOLIO_MAX_AGE_SECONDS` | `5`; portfolio and risk estimate freshness |
| `MT5__LOGIN`, `MT5__SERVER` | Expected identity for explicit read-only diagnostics; secret fields |
| `MT5__PASSWORD` | Unused: adapter attaches without login or account switching |
| `MT5__TERMINAL_PATH` | Explicit local terminal executable; excluded from snapshots |
| `MT5__READ_ONLY` | Typed bounds, verified symbol overrides, spread limits, calendar and UTC grid anchors; see MT5 setup |
| `TELEGRAM__BOT_TOKEN`, `TELEGRAM__CHAT_ID` | Empty secret fields; unused in stage 1 |

Fractions/age limits above are provisional defaults for tests and scaffolding. The
operator must establish appropriate instrument policies from broker conditions and
validation. Do not treat these values as an investment recommendation. Invalid or
missing critical input yields denial; thresholds must not be weakened to make a test pass.

The production manifest starts with `schema_version = 1` and `strategies = []`. Approved
entries eventually need complete rules, supported symbols, exact version, evidence hash
and operator approval reference. Passing research criteria alone must leave a strategy
experimental/validated. No credentials belong in this file or research artifacts.

## Offline operation

```sh
uv run --no-sync codex-trading check-config
uv run --no-sync codex-trading status
uv run --no-sync codex-trading init-db
```

Status reports configuration, not observed infrastructure health. A generic
`operation_failed` JSON event and exit code 2 indicate failure; review configuration
locally without copying secret inputs into logs/chat. Library callers can handle typed
validation errors but must not print `.errors()` inputs or raw settings.

For direct offline evaluation, explicitly open `SQLiteJournal` and pass it with Settings
to `runtime.build_decision_service`. Supply real sourced inputs only when providers exist.
The tests use isolated synthetic inputs and temporary files; no default signal is invented.
Do not write a loop around the current PAPER_ACCEPTED result expecting fills or positions.

Use SQLite's online backup API for a consistent backup; copying only the main file while
WAL is active can lose committed data. Preserve complete immutable dataset directories,
code revision, lockfile and configuration evidence. Test restore and content hashes before
any execution stage. Append-only triggers support application auditing, not hostile-admin
tamper resistance. No encryption-at-rest or off-host backup is configured here.

## Windows reads and later service deployment

On the existing Hetzner Windows host, read-only setup uses a dedicated directory,
virtual environment and protected Windows identity/ACLs. No scheduled task or service is
installed. Confirm the
Windows version, CPython 3.12 x64, terminal build and supported broker symbols, suffixes,
trading hours, lot/step/contract sizing, margin mode and demo account. Obtain credentials
out of band into a protected environment or secret store; never put them in Git, source,
logs, prompts or reports. Do not copy Matrades configuration.

The adapter and opt-in tests now exist; actual Hetzner verification remains an operator
step described in [MT5 setup](mt5-windows.md). A separately authorized execution stage must
build safe reconciliation/protection and test recovery
after process crashes, terminal reconnects, stale feeds, disk exhaustion, clock skew and
duplicate execution attempts. Use a single supervised process with bounded polling,
shutdown and restart policy. Reconcile broker orders/deals before resubmission after an
ambiguous response; the current SQLite paper idempotence is not broker exactly-once execution.

Telegram Bot API delivery requires a later adapter, protected token/chat configuration,
bounded timeouts, redacted errors, retry policy and rate handling. Never log a token-bearing
API URL. Local safety must keep functioning when Telegram or Codex is unavailable.
No telemetry is sent in stage 1.

Create a private GitHub repository and push reviewed source in separate work. Configure
branch protection, require both CI matrix jobs and review dependency/action updates.
The supplied workflow has read-only permissions, no deployment or broker secrets, and
does not use `pull_request_target`. Hosted Windows/Linux test results remain unverified
until the workflow actually runs.
