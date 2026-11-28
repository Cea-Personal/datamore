# Start protected PAPER observation

For an already configured Windows folder, use the
[current installation guide](WINDOWS_CURRENT_INSTALLATION.md). The dated update ZIP
below is historical installation material; do not rerun preparation to clean up files.

This uses the existing Python environment and tested MT5 installation. It prepares
the supplied Octa evidence automatically. No credential copying, account switching,
broker orders, automatic strategy approval or LIVE enablement is involved.

## 1. Copy this update to Windows

Stop any existing Codex Trading worker before replacing source files. Extract
`tradercodex-paper-news-2026-10-20.zip` into the existing project directory:
`C:\Users\Administrator\desktop\tradercodex`. The ZIP contains paths beginning with
`src`, `config`, `scripts`, `tests` and `docs`; merge them into that directory.
It contains no `.env.windows`, credentials, runtime databases or replacement base
worker/risk/assurance policies. Keep the existing `.venv` and MT5 installation.

## 2. Prepare once

Use PowerShell in the Windows user session that runs the intended MT5 terminal:

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
.\scripts\windows\Initialize-PaperTrading.ps1
```

The existing `.env.windows` must already select `PAPER` and contain the expected
terminal path, login and server used by the successful read-only MT5 tests. These
are checked locally and are not displayed. Do not paste that file into chat.

The preparation command:

- Preserves `.env.windows` and the base worker, assurance and portfolio files.
- Binds generated configuration to hashes of the configured account/server.
- Applies the supplied EURUSD/XAUUSD/BTCUSD symbol mappings and five candle anchors.
- Sets separate broker quoting/trading sessions in `Europe/Helsinki`, including the
  documented 2026 wintertime exceptions. Unpublished exceptions stay unknown.
- Sets provisional PAPER spread ceilings of 14, 32 and 3100 broker points,
  respectively. A stricter existing ceiling is retained.
- Writes separate contract/cost records: contract sizes 100000, 100 and 1;
  zero separate commission and zero active swap charges from the supplied evidence.
- Labels slippage of 1 basis point per side as a planning assumption, not a
  measured cost; cost records remain unverified. It never renews old observations.
- Enables Forex Factory current collection and resumable 30-day historical
  backfill, plus the configured public news sources.
- Leaves the risk kill switch and persistent emergency entry protection ON.

Private generated files are under `config/paper-generated/`; the pointer is
`config/paper-setup.windows.json`. Do not edit account hashes by hand. The setup
refuses an account change, an existing execution-enabled configuration, another
running worker, or expired session evidence. Rerunning does not authorize trading.

## 3. Start

Keep MT5 open and connected to the intended account, then run:

```powershell
.\scripts\windows\Start-PaperTrading.ps1
```

This starts the existing PAPER worker supervisor and a separate public-source
collector. The worker uses MT5 for read-only prices/account data; the public
collector makes no MT5 calls. Both stop when this foreground stack stops.
No Codex scheduled task is needed. No new package or paid API subscription is needed
for these collectors. Codex's connected finance plugins are optional research tools
and are not dependencies of the Windows worker.

This is **protected observation**, not a claim of simulated fills or readiness for
DEMO. Strategies remain DRAFT until exact-version historical validation and PAPER
authorization exist. Missing history, unknown sessions, stale/unverified costs or
unavailable required news continue to block candidates. Those are reported gaps,
not reasons to weaken the safeguards.

## 4. Verify in another PowerShell window

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
$env:PYTHONPATH = (Resolve-Path '.\src').Path
.\.venv\Scripts\python.exe -m codex_trading.operations.cli health --state-root var
Get-Content '.\var\logs\sources.jsonl' -Tail 5
```

Check advancing UTC timestamps, worker/supervisor/terminal/broker/account identity
health, and `source:` observations. The source log identifies each provider as OK,
cached, unavailable or HTTP-rejected. Calendar backfill can be PENDING while its
five-minute pacing completes missing weeks; restarts reuse saved weeks.

`var/fundamentals-news.json` contains normalized sourced headlines; `var/news.sqlite3`
retains receipts/revisions and source status. `var/calendar.sqlite3` retains calendar
observations and historical progress. These are included by the existing `var`
SQLite/JSON backup process. Use restricted local access to the generated account
files and runtime data.

Overall health may correctly be `ready: false` while entry protection is on or
analysis lacks sufficient validated history. Do not delete the emergency file or
change `kill_switch` simply to make this value true.

For unavailable news/calendar sources or stale scan health, use the
[PAPER diagnostic update](WINDOWS_PAPER_DIAGNOSTICS.md). It also includes a read-only
inspection of the prerequisites for the Mac-to-Windows Codex bridge.

## Stop and restart

```powershell
.\scripts\windows\Stop-Trading.ps1
```

Wait for the foreground process to exit. For an intentional later restart, remove
only the stop request; leave emergency protection and all risk lockouts intact:

```powershell
Remove-Item '.\var\STOP_REQUESTED' -ErrorAction SilentlyContinue
.\scripts\windows\Start-PaperTrading.ps1
```

For unattended startup, RDP/reboot acceptance and recovery, retain the existing
[Windows operations runbook](WINDOWS_OPERATIONS_RUNBOOK.md). These scripts do not
register tasks, install services or enable Windows automatic login.

## Evidence limits

The supplied session schedule is bounded through November 1, 2026 and expires at
`2026-11-02T00:00:00+02:00`. Adjusted quoting hours and BTC transition hours for
October 25–31 are unknown. Today's weekly hours do not certify older history.
The supplied contract/cost observation is dated October 20 and retains its original
24-hour freshness limit. These dates are visible in the generated files.

See [source configuration and verified checks](FINANCE_DATA_SOURCES.md) and
[remaining validation before simulated entries](WINDOWS_PAPER_TO_DEMO_NEXT_STEPS.md).
No real Windows worker, deployment, broker execution or infrastructure recovery
acceptance was performed on the development Mac.
