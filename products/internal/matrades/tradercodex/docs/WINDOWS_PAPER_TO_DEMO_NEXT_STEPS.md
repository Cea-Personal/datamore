# After the 16 MT5 tests: PAPER observation, validation, then DEMO

**Updated October 20:** use the [two-command Windows quick start](WINDOWS_PAPER_QUICK_START.md)
to prepare supplied broker evidence, configure public sources and start protected
PAPER observation. It replaces the manual account-hash and configuration preparation
below. The remaining sections describe the validation gates and the older manual
procedure for reference; they are not additional steps required by the quick start.

The operator reported that all 16 read-only Windows tests passed on 2026-10-20.
The development host did not independently access Hetzner or submit an order.
This establishes the reported data/account/history integration result. It does not
establish strategy profitability, operational recovery or demo order execution.

The base repository defaults remain inactive: six DRAFT strategy versions,
zero authorizations, no worker evidence/cost files, unbound worker/risk/assurance account
references, an empty fundamental bundle, disabled Forex Factory collection and no
verified broker session schedule. The new preparation command creates a separate
account-bound configuration from supplied evidence and enables the news/calendar
collectors. It preserves those base files and any existing Windows credentials.

## Current setup status, 2026-10-20

There are two distinct acceptance outcomes: a running PAPER observation worker and
an authorized PAPER strategy producing simulated fills. The first can operate with
entry protection on and visibly blocked analysis. The second requires every data,
strategy, assurance and portfolio gate to pass. PAPER does not waive these checks.

| Item | Current evidence and remaining work |
|---|---|
| Windows MT5 connection and symbol mapping | Operator reports all 16 tests passed for EURUSD/XAUUSD/BTCUSD. Retain the tested mappings. |
| Broker clock policy | Octa's dated 2026 notices now support `Europe/Helsinki` for EET/EEST. Update the old MetaQuotes evidence reference in the Windows environment; preserve clock/freshness tolerances. |
| Broker sessions | Quick preparation generates account-bound, separate quote/trade windows and dated Forex/gold overrides. Unpublished transition quoting/BTC hours remain unknown. |
| Candle anchors/history | Preparation applies the five supplied observed anchors. Runtime still rejects mismatched grids and unverified historical session coverage. |
| Costs/spreads | Preparation writes instrument-specific provisional spread caps, contract/cost records and portfolio cost allowances. Slippage remains an unverified planning assumption. |
| Account binding | Preparation derives matching private worker/risk/assurance hashes from the existing Windows environment, without copying credentials. |
| Fundamental inputs | Preparation enables Forex Factory with resumable backfill and separate Octa/Fed/ECB/H.15/BLS/BEA/CoinDesk collection. Provider failures remain visible; BLS rejected direct requests on the development host. |
| Strategies | All six versions are DRAFT; validation references, authorizations and worker evidence files are empty. No authorized simulated trades can occur with these defaults. |

The detailed supplied observations, verified publications and outstanding limits are
in [the broker review](WINDOWS_BROKER_OBSERVATION_REVIEW_2026-10-20.md). Research drafts
under `research/output/` are evidence for review, not loadable production files.

## 1. Make the tested source load outside the diagnostic console

Open a fresh PowerShell window as the Windows user who runs the intended MT5 terminal.
Keep the trading worker stopped. For the first foreground observation, use the
existing tested virtual environment and explicitly select this checkout's source.
No dependency reinstall is needed merely because broker evidence was documented.

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
$Root = (Get-Location).Path
$env:PYTHONPATH = (Resolve-Path '.\src').Path
.\.venv\Scripts\python.exe -c "import codex_trading.cli as c; print(c.__file__)"
.\.venv\Scripts\python.exe -m codex_trading --help
```

The supervisor's child worker inherits this foreground `PYTHONPATH`. A new console
or logon task does not inherit it automatically. Before unattended startup, use the
locked installation procedure in [the operations runbook](WINDOWS_OPERATIONS_RUNBOOK.md)
and verify source resolution in that startup environment. If repair/reinstallation
is actually needed and the existing Python launcher/uv prerequisites are available:

```powershell
py -3.12 -m uv sync --locked --all-extras --reinstall-package codex-trading
if ($LASTEXITCODE -ne 0) { throw 'Project reinstall failed. Keep the worker stopped.' }
```

Require this checkout's `src\codex_trading\cli.py` and help containing `mt5-catalog`.
Repeat the 16-test command from the symbol troubleshooting guide after the reinstall;
do not rely on tests that passed only under a different source path.

## 2. Save the verified MT5 settings and bind one PAPER account

Edit `.env.windows` locally and preserve the existing credentials/terminal path. Save
one copy of the verified symbol mapping key, replacing its earlier empty/two-symbol
value rather than appending duplicate keys:

```dotenv
CODEX_TRADING_MODE=PAPER
CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES='{"EURUSD":"EURUSD","XAUUSD":"XAUUSD","BTCUSD":"BTCUSD"}'
CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_ZONE=Europe/Helsinki
CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_REFERENCE="Octa 2026 EET/EEST notices; winter: https://www.octabroker.com/company/news/wintertime-schedule-change/ ; spring notice published 2026-02-25"
```

Preserve the tested quote-age and clock-tolerance limits. The broker was reported as
Octa Markets Incorporated, while the earlier reference named MetaQuotes-Demo. The
updated reference is based on the dated Octa publications reviewed in the broker
report. It does not assert that the terminal transition has already been observed.
Do not change the Windows clock or terminal account to fit a profile.

Read the intended account locally:

```powershell
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-account
```

Use its `identity.account_ref`, `identity.server_ref` and account currency locally.
Do not paste account details, credentials or the environment file into chat.
Configure the existing files with matching values:

| File | Fields and purpose |
|---|---|
| `config/worker.json` | `execution.account_ref`, `execution.server_ref`, `execution.mode: PAPER`, `execution.demo_enabled: false`. |
| `config/portfolio.json` | Matching `account_ref`, `server_ref`, actual `currency`; preserve conservative limits and `kill_switch: true` for initial observation. |
| `config/assurance.json` | Matching `expected_account_ref`, `expected_server_ref`; establish instrument-specific `max_spread_points`. |

Keep `var/EMERGENCY_DISABLE` present. Do not remove persistent risk locks or reuse
another account's runtime state. Initially one worker controls one configured account.
PAPER can read a real or demo account without sending broker orders; later DEMO
execution independently requires an actual demo account.

## 3. Prepare analysis inputs and verify their gaps

These are required before analysis can be accepted and PAPER entries can occur.
They are not all prerequisites for the protected observation run in step 4: missing
anchors/news/session inputs can remain visibly BLOCKED while quotes, account state
and process health are observed. Starting that process is not full PAPER acceptance.

Use [the read-only broker parameter inspector](WINDOWS_BROKER_PARAMETERS.md) to
collect spread samples, closed-candle grid candidates and contract/swap metadata.
It reuses the existing adapter and does not approve or apply those observations.

- Establish broker-verified D1/H4/H1/M15/M5 candle anchors in the existing
  `CODEX_TRADING_MT5__READ_ONLY__BAR_ANCHORS` map. The worker requires these explicitly.
  Its default initial history request is 300 bars per timeframe and instrument;
  subsequent synchronization reuses validated Parquet history.
- Supply actual broker session windows through
  `CODEX_TRADING_MT5__READ_ONLY__SCHEDULE_FILE`, using the schema in
  `config/mt5-sessions.example.json`. That example currently has no windows.
  Analytical London/New York session definitions do not establish broker opening hours.
  The operator's hours and the dated Octa notice are now recorded. Remaining software
  work is required: `VerifiedSchedule.windows` currently serves both trading checks
  and candle coverage checks. EURUSD/BTCUSD quote during five minutes when orders
  are not permitted. A single shared window can falsely reject those valid candles
  or wrongly permit orders. Separate those calendars and test the actual boundaries
  before applying a server-bound schedule and the seasonal overrides. The research
  draft must not be assigned to `SCHEDULE_FILE`.
- Verify each instrument's costs independently. The observed gold contract size was
  100 and Bitcoin's was 1; do not apply one generic forex lot model. Octa's published
  zero separate commission and swap-free terms are now recorded; do not add spread
  markup twice or activate inactive raw swap coefficients. Realized slippage remains
  unmeasured. Use an explicitly documented conservative research assumption or
  existing execution evidence; do not place orders just to measure it.
  `config/strategy-costs.example.json` is explicitly synthetic research input.
  Runtime `worker.costs` points to separate `CurrentCosts` records, whose schema is
  in `src/codex_trading/assurance/models.py`; it cannot load that bare example as a
  complete current-cost record. Set portfolio `cost_per_lot` consistently.
- Configure and validate Forex Factory separately using
  [the existing calendar guide](FOREX_FACTORY_INTEGRATION.md). The collector reads
  public data only after explicit source verification and enablement. The worker
  consumes its stored observations through `calendar_config`; HTTP collection runs
  separately from protective position management.
- Replace `config/fundamentals.example.json` as the live input with an explicitly
  selected, fresh fundamental bundle. The default is empty. This repository has
  file ingestion and the calendar collector; automatic central-bank, broader-news
  and Bitcoin-news collectors are not supplied. Those require implementation or
  controlled timestamped ingestion. Calendar success never establishes news coverage.

Missing inputs must remain visible as blocked/unknown. Do not weaken source coverage,
age, session, spread or statistical gates to make the worker report ready.

## 4. Run a PAPER observation worker with entries disabled

After the account bindings and intended file paths above are configured:

```powershell
$Root = (Get-Location).Path
New-Item -ItemType Directory -Path '.\var' -Force | Out-Null
New-Item -ItemType File -Path '.\var\EMERGENCY_DISABLE' -Force | Out-Null
.\.venv\Scripts\python.exe -m codex_trading.execution.worker --check --config config/worker.json --env-file .env.windows
if ($LASTEXITCODE -ne 0) { throw 'Configuration check failed. Keep the worker stopped.' }
```

The current `--check` validates WorkerConfig, the registry and the portfolio schema.
It does not connect to MT5, validate all referenced inputs, establish full readiness,
or require that nullable PAPER account references have been filled. It can return
`configuration: VALID` for the inactive defaults. Inspect the bindings and actual
runtime health instead of treating that output as trading approval.

Keep PAPER mode, the emergency file and kill switch in place, then start in the foreground:

```powershell
.\scripts\windows\Start-Trading.ps1 -Root $Root
```

In another PowerShell window at the same project root:

```powershell
.\.venv\Scripts\python.exe -m codex_trading.operations.cli health --state-root var
Get-Content '.\var\logs\worker.jsonl' -Tail 50
```

Confirm worker heartbeats, expected account, fresh quotes, per-symbol analysis status,
Parquet synchronization, account reconciliation and SQLite persistence. A running
process alone is insufficient. `risk: BLOCKED` is expected while entries are disabled;
analysis also remains blocked while its required inputs are missing. The six DRAFT
strategies generate no authorized trading candidates or virtual fills.

Stop gracefully when finished:

```powershell
.\scripts\windows\Stop-Trading.ps1 -Root $Root
```

The stop request persists. Investigate and reconcile state before removing it for a
later restart, following the operations runbook. Never delete databases or unknown
orders to obtain a clean startup.

For a later restart after an expected, verified graceful stop, confirm no worker is
still running and retain `EMERGENCY_DISABLE` and `kill_switch: true`. Remove only the
acknowledged stop-request file, then start again from a console with the checkout's
`PYTHONPATH` set:

```powershell
Remove-Item -LiteralPath '.\var\STOP_REQUESTED'
.\scripts\windows\Start-Trading.ps1 -Root $Root
```

That command is conditional on the state review above. Do not use it to override an
unexplained stop or persistent risk lockout.

## 5. Establish strategy evidence before PAPER entries

Use the existing Stage 3 verifier against the collected real broker history, with
verified costs and predeclared chronological development/holdout periods. Evaluate
each exact strategy version and instrument separately. Review expectancy, uncertainty,
drawdown, execution ambiguity, session/regime coverage and missing information.
The exact CLI options can be inspected without broker access:

```powershell
.\.venv\Scripts\python.exe -m codex_trading.strategies.cli verify --help
```

See [Stage 3](STAGE_3_STRATEGY_ENGINE.md) for the actual input/output contracts and
[Stage 4](STAGE_4_TRADE_ASSURANCE.md) for the independent assurance thresholds. A
successful CLI exit means an artifact was produced, not that its strategy passed.
Research output cannot be activated by pointing production directly into `research`.

Only evidence that passes review can support an operator authorization binding exact
strategy/version, specification/evidence hashes, instrument, PAPER mode and validity
interval. Copy reviewed evidence into an explicit operator-owned production location,
list it in `worker.evidence_files`, and review the corresponding registry state and
authorization. Research and backtests do not make those edits automatically.

After review, PAPER entries additionally require cleared operational blocks and
operator-approved risk policy. Remove no lock merely to force a trade. Observe actual
candidate -> assurance -> risk -> simulated execution -> management -> journal behavior
across relevant market sessions. No candidate is also a legitimate outcome.

## 6. DEMO execution and operating acceptance

Only after PAPER acceptance and explicit operator authorization, prepare DEMO with
matching environment/worker modes, `demo_enabled: true`, the verified demo account,
separate runtime state from PAPER, approved exact DEMO strategy authorizations and
current evidence/cost/source inputs. Preserve the PAPER journals. These are configuration
review steps; this guide has not enabled them.

The existing `tests/integration/test_demo_acceptance.py` checks are read-only, refuse
real accounts and do not create a trade. The protection check skips without an existing
worker-owned demo position; that skip is not protective-order acceptance. Use the
actual configured DEMO paths and commands in [Stage 6](STAGE_6_EXECUTION.md).

Before unattended DEMO, separately observe an authorized strategy's actual demo fill,
broker SL/TP, management, expiry and reconciliation. Verify worker restart/crash,
duplicate-worker refusal, MT5/network interruption, unknown-order handling, backup
restore, RDP disconnect and Windows restart. Record actual outcomes; unit tests cannot
substitute for this infrastructure acceptance. LIVE stays unavailable.

After those operational checks, use the existing `Register-TradingTask.ps1`, Telegram
opt-in and backup scripts in [the Windows runbook](WINDOWS_OPERATIONS_RUNBOOK.md).
MT5 and Python use the same interactive Windows user session. Reboot recovery currently
requires secure operator sign-in; no automatic Windows login has been configured.

No worker, scheduled task, notification, account switch or broker write was run while
preparing these instructions.
