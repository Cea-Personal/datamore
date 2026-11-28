# One Windows project, one current code bundle

**24 October update:** use the single `tradercodex-current-windows.zip` code bundle and
[historical-data handoff guide](WINDOWS_RESEARCH_DATA_ACCESS.md). The dated October 22
bundle and observations below are retained as installation history. Do not replay old patches.

The earlier update ZIPs were incremental installers, not separate trading systems.
The intended active project is `C:\Users\Administrator\desktop\tradercodex`. Preserve
that existing installation and identify its active configuration paths before archiving
any nested folder. The Windows server has not been inspected remotely by this task.

## Findings from the supplied 19:09 UTC diagnostic on October 22

The worker, scanner, journal, supervisor, broker and all three current quotes were fresh
and healthy. The completed scan checkpoint was seven minutes old, consistent with the
configured M15 scan cadence. The stored EURUSD stale-quote failure preceded the latest
healthy quote; it is a historical observation, not proof of a continuing outage.

The current Forex Factory calendar and Octa/Fed/ECB/rates/BEA/CoinDesk sources were working.
Forex Factory's **historical calendar pages returned HTTP 403**. BLS CPI and employment
feeds also returned HTTP 403; EURUSD still reported missing employment coverage. Current
calendar availability does not supply that missing news category or historical evidence.
The 84 retained news records are collected source records, not trade candidates or profits.
Do not reset failure counters or repeatedly request denied pages to hide those gaps.

Analysis was blocked for every instrument by historical candle completeness. Stored chunk
row and missing-open counts include overlapping requests; they are not unique-candle counts.
The verified quoting schedule covers only **2026-10-20 11:36:34.684654 UTC through
2026-11-01 22:00 UTC**. The requested D1/H4/H1 windows extend earlier. The supplied current
schedule cannot verify older holidays, session interruptions or seasonal changes.

This code update fixes how the existing cache is used:

- Each scan reads its requested window and current validation-policy generation, rather
  than inheriting the status of every older overlapping chunk in the catalog.
- Actual cached candles are rechecked using the existing Stage 1 quality validator,
  verified quote hours and broker candle grid, including seasonal daily boundaries.
- Continuous scans append newly requested intervals instead of repeatedly downloading
  entire acquired chunks with unresolved gaps. Stored gaps remain blocking; the existing
  explicit `mt5-sync` repair command still retries incomplete chunks when requested.
- The diagnostic reports the current window's quality reasons and a bounded sample of
  missing opens separately from catalog totals. Historical calendar failures now expose
  their actual reason instead of generic `PENDING`.

The update does **not** backdate schedule evidence, manufacture missing candles, reinterpret
HTTP 403 as success, or approve a strategy. D1/H4/H1 can remain blocked until suitable
historical session evidence and any actual missing broker bars are established. A recent
M5 window may recover independently when its actual candles pass every existing check.
`risk: NEW_ENTRIES_DISABLED` remains expected for this protected observation run.

## Keep these in the active project

| Item | Why it stays |
|---|---|
| `.venv\` | The existing Windows Python environment; never replace it with a Mac environment. |
| `.env.windows` and other private `.env` files | Local credentials and terminal settings. Keep private. |
| `config\` in its entirety | Account binding, risk limits, strategy permissions and source settings. Keep `paper-generated\` and `paper-setup.windows.json`. |
| `var\` in its entirety | SQLite state, risk locks, emergency/stop files, Parquet history, logs, observations and backups. |
| `src\` | The current application code. |
| `tests\` | One current test suite, including its fixtures. Tests from successive updates merge here; they are not separate applications. |
| `scripts\`, `requirements\`, `vendor\` | Windows commands, dependency requirements and the verified offline wheel. |
| `pyproject.toml`, `uv.lock` | Project definition and locked dependencies. |
| `docs\`, `workflows\`, `.agents\`, `AGENTS.md`, `README.md` | Operating instructions and research workflows. |
| `research\`, `exports\`, `.git\`, `.github\`, `.codex\` if present | Existing research/evidence, references, version control and local tooling. Preserve during cleanup. |

Do not clear account hashes, delete test files to hide failures, remove risk locks,
reinitialize the project or recreate the environment as part of folder organization.

## Old ZIPs and nested extracted copies

The following archives are superseded by the single consolidated code bundle:

- `tradercodex-paper-news-2026-10-20.zip`
- `tradercodex-paper-diagnostics-2026-10-20.zip`
- `tradercodex-source-recovery-2026-10-22.zip`
- `tradercodex-test-isolation-2026-10-22.zip`

The earlier `codex-mt5-*.zip`, `codex-metaquotes-time-fix.zip` and
`codex-windows-backup-fix.zip` updates are also superseded. Their changes are included
in the complete current source. The inventory script recognizes their exact known names.

The archives themselves are installation material. Once the installed code has been
verified, keep them in a separate archive outside the active project, rather than mixing
them with its files. No automatic archiving or deletion is performed by this update.
Their known release-receipt JSON files can stay with those archives after verification.
`CODEX_TRADING_CURRENT_RELEASE.json` is the new current-code receipt and stays at the root.

An extracted folder such as `tradercodex-paper-news-2026-10-20\` requires review first.
It might still hold configuration or data referenced by the running installation.
Do not move or delete it based on its name. Unknown files also stay until identified.
The folder inventory does not inspect running processes or the Python import location,
so it never grants permission to delete a nested copy.

## Inspect the current Windows folder first

There is no need to download another file to obtain the initial listing. In PowerShell:

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
Get-ChildItem -Force | Select-Object Mode, Name
$PaperSetup = Get-Content '.\config\paper-setup.windows.json' -Raw | ConvertFrom-Json
$PaperSetup | Select-Object worker_config, news_config, calendar_config
```

Share that output to identify the folders to preserve. It prints names and three selected
configuration paths, not environment values or credentials. If the pointer is missing,
share that error instead of running initialization again. Do not paste `.env.windows`.

The consolidated bundle also includes `scripts/windows/Inspect-TradingFolder.ps1` for
future use. It reads only top-level names and those same selected paths, classifies
known items and prints JSON. It never moves, deletes, installs or starts anything.
On Windows, use the existing `Test-ScriptSyntax.ps1` to validate it before use.

## Single consolidated code bundle

`tradercodex-current-windows-2026-10-22.zip` contains the complete current source,
tests, Windows scripts, documentation, workflows and offline dependency material.
It supersedes the earlier incremental update packages for this existing installation.
It is a **code update**, not a fresh installation or proof of PAPER/DEMO readiness.

It deliberately excludes **all `config\` files**, `.env.windows`, `.venv\`, `var\`,
Git metadata, local Codex settings, exported reference material and research results.
Merging it into the existing project preserves the operator's account, credentials,
risk policies and recorded state. Do not extract it as a second project and run from
inside that new folder. It does not run initialization, source-counter resets,
strategy activation, service installation, cleanup or broker commands.

Review the initial folder listing before applying it. Once the active root is confirmed,
stop the stack and wait for it to exit, back up the existing code, then merge this one
bundle into that root. The existing environment still needs `truststore==0.10.5`;
if it is already installed, do not reinstall it. The source-recovery guide contains the
offline bootstrap/install commands if needed. Keep operator configuration and runtime
data in place, and keep the stack stopped until the offline acceptance tests pass.

For the already confirmed active root, request a graceful stop before merging the bundle:

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
.\scripts\windows\Stop-Trading.ps1
```

Wait for the foreground PAPER stack to exit. Back up the existing code before overwriting
it. With the consolidated ZIP copied directly into that root, merge its contents there:

```powershell
Expand-Archive -LiteralPath '.\tradercodex-current-windows-2026-10-22.zip' -DestinationPath '.' -Force
```

For reference, the offline dependency/acceptance sequence after a reviewed code merge is:

```powershell
.\.venv\Scripts\python.exe -m ensurepip --upgrade
if ($LASTEXITCODE -ne 0) { throw 'pip bootstrap failed.' }
.\.venv\Scripts\python.exe -m pip install --no-index --find-links '.\vendor\wheels' --require-hashes -r '.\requirements\windows-news.txt'
if ($LASTEXITCODE -ne 0) { throw 'Dependency verification failed.' }
.\scripts\windows\Test-ScriptSyntax.ps1
.\.venv\Scripts\python.exe -m pytest -q -m 'not integration and not calendar_integration'
if ($LASTEXITCODE -ne 0) { throw 'Offline acceptance failed; keep the stack stopped.' }
```

This installs only the pinned bundled library when needed. It does not rerun project
initialization, change the configured account or start a worker. The optional standalone
public-calendar recovery steps still require their explicit operator action; they are
not run merely by organizing files.

After all offline checks pass, restart protected observation using the existing setup:

```powershell
Remove-Item '.\var\STOP_REQUESTED' -ErrorAction SilentlyContinue
.\scripts\windows\Start-PaperTrading.ps1
```

Leave this window running. After the next completed analysis cycle, use a second
PowerShell window in the same project root:

```powershell
.\scripts\windows\Test-PaperTrading.ps1
```

The saved report remains `var\diagnostics\paper-latest.json`. Its new
`current_history_inputs` section shows the requested start/end, closed-candle count,
completeness, quality issues, missing-open count and up to eight example UTC timestamps
per instrument/timeframe. `history_quality` still describes catalog totals; those old
labels do not change just because a newer window validates. Confirm advancing worker
timestamps and a completed scan, then review those current-window reasons. On an update
of an existing database the section is empty until the worker completes timeframe reads.
Do not expect every analysis block to disappear: compare the requested windows with
`historical_session_evidence` and retain genuine missing-data blocks.

This local diagnostic performs no source fetches or broker requests. Leave
`EMERGENCY_DISABLE`, risk lockouts, configured kill switches and strategy approvals intact.
Code changes can invalidate strategy evidence fingerprints; revalidation requires the
existing review process and is never performed automatically by this update.

Use this document as the current organization guide. Earlier dated fix guides remain
historical references; do not replay every old patch or repeat their installation steps.
Outstanding publisher, calendar, history-quality and Windows acceptance issues still
need their actual results evaluated. A consolidated archive does not resolve missing
market evidence or grant trading permission.

## Verification scope

The current verification results are recorded in `CODEX_TRADING_CURRENT_RELEASE.json`
inside the consolidated bundle: **983 offline tests passed, 21 external integration
cases deselected, 89% overall coverage, Ruff lint/format passed, strict mypy passed
for all 106 source files**. New cases exercise cache-window isolation, real gaps,
append-only synchronization with explicit repair, absent/mismatched session evidence,
policy generations, chronological receipts, seasonal daily boundaries, safe diagnostics
and independent current/historical calendar health. Broker and network inputs are mocked.
This update changes historical input handling and source
health reporting; it preserves the execution and risk gates. Every packaged file is
covered by a SHA-256 release manifest;
no account configuration, private environment, virtual environment or runtime database is
included. Windows folder layout, native PowerShell execution and deployment acceptance
remain operator checks; no cleanup or Windows test was performed remotely.
