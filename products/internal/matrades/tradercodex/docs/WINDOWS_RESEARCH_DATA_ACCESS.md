# Give Codex historical-data access using your existing Remote Desktop connection

Use a **read-only file handoff first**. No SSH installation, public trading endpoint,
broker password sharing or account changes are required. This delivers historical
research data to this Mac project; it does not give this chat continuous server access.

## 1. Use the consolidated code in the existing Windows folder

The code update is `tradercodex-current-windows.zip`. Merge it into the existing
`C:\Users\Administrator\Desktop\tradercodex` folder. Do not create another nested
installation or run the old patch archives. Your `.env.windows`, `.venv`, `config`
and `var` are preserved: they are excluded from this code update.

Before updating, stop PAPER through the existing script and wait for its window to exit:

```powershell
Set-Location 'C:\Users\Administrator\Desktop\tradercodex'
.\scripts\windows\Stop-Trading.ps1
```

Keep a local copy of the existing code, `config`, and runtime state outside this folder
before merging the update. In particular, keep the history catalog databases with their
Parquet files. The update migrates history catalogs from version 1 to version 2; old
code cannot read version 2. Use a backup from before migration for a rollback.
The existing backup utility can back up the default `var` tree without exposing secrets:

```powershell
.\scripts\windows\Backup-Trading.ps1 -Destination '..\tradercodex-state-backups'
```

If your configured Parquet root is outside `var`, back up that location too. Keep these
backups on your server; they are **not** the research archive to send to Codex.

After copying the consolidated ZIP into the project root:

```powershell
Expand-Archive -LiteralPath '.\tradercodex-current-windows.zip' -DestinationPath '.' -Force
.\scripts\windows\Test-ScriptSyntax.ps1
```

This release adds no dependencies. Use the existing working Python 3.12 environment.
The offline Windows acceptance command, if needed after the update, remains:

```powershell
$env:PYTHONPATH = (Resolve-Path '.\src').Path
.\.venv\Scripts\python.exe -m pytest -q -m 'not integration and not calendar_integration'
```

## 2. Collect and export — one Windows command

Leave MT5 open and logged into the broker account already pinned by `.env.windows` and
the prepared configuration. Run in the **same Windows user session** as MT5:

```powershell
.\scripts\windows\Export-ResearchData.ps1
```

The script reads the existing `config/paper-setup.windows.json` pointer, including your
broker symbol overrides, timestamp interpretation and candle anchors. It does not
initialize a replacement configuration or switch accounts. The actual prepared files
may remain under `config/paper-generated/20261020T204959Z-255b93df/`.

It requests two years of D1/H4/H1/M15/M5 data for EURUSD, XAUUSD and BTCUSD. It uses a
separate resumable cache under `var/research-history`. Each pass has a bounded request
budget; at most three passes run. If interrupted, rerun the same command: committed
intervals are reused. Requests retrieve historical rates only; there is no order API.

At completion it prints the **actual archive path**, its SHA256 and any remaining
request intervals. The ZIP is under `var/research-exports/`, with a timestamp filename.
Use the printed path, not a guessed date. If intervals remain, rerun the same command.
`UNKNOWN` quality is different from a request that has not been attempted.

If MT5 cannot supply the requested depth, the archive records that limitation. The
terminal's chart/history bar limit and the broker's retention can restrict availability.
Do not create candles to fill missing history. We can assess actual coverage after intake;
changing chart history preferences, if necessary, is a separate local terminal choice.

## 3. Copy that ZIP to the Mac

In your Mac Remote Desktop/Windows App connection, enable folder redirection for a
**dedicated transfer folder**. Reconnect if the client requires it. In the Windows
session, open File Explorer → This PC and copy the printed export ZIP into the redirected
folder. Microsoft documents supported folder/file redirection in
[Windows App](https://learn.microsoft.com/en-us/windows-app/device-audio-folder-redirection-teams).
Share only the transfer folder, not your entire Mac home folder.

Copy the archive from that transfer folder into this project's `research/incoming/`
directory on the Mac, or attach the ZIP in this conversation. Create `research/incoming`
if it does not yet exist. Tell Codex which file you copied; Codex handles the remaining
inspection, intake and research. **Do not send `.env.windows`, terminal configuration,
passwords, Telegram tokens or the general runtime backup.**

The export includes prices, spreads/volumes, contract specifications, hashed account/server
references, dated session/cost observations and available receipt-preserving public-news
and calendar projections. It excludes login numbers, raw server names, credentials,
open positions, trade journals and execution permissions.

For a checksum comparison on Windows, use the archive path printed in step 2:

```powershell
$Archive = Get-ChildItem '.\var\research-exports\*.zip' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Get-FileHash -LiteralPath $Archive.FullName -Algorithm SHA256
```

## 4. What Codex does after the handoff

The offline importer checks archive bounds, paths, allowed files, hashes, schemas and
Parquet contents. It installs an immutable dataset under `research/output/intake/`.
It cannot write runtime configuration or make a broker request.

Codex then registers the fixed six-family × three-instrument research batch, recording
the real registration time, chronological development/OOS/walk-forward periods, exact
code and rule versions, source receipts, missing inputs and outcomes. Reports distinguish
exploratory research from admissible validation. No successful result activates a strategy.

An archive can contain valid prices while still lacking historical event coverage,
date-valid session evidence or verified costs. Those cases receive explicit blocked
results; they are not counted as profitable strategies. Later news cannot enter earlier
signals, and a current calendar does not certify past coverage or broader news.

## 5. Optional: resume PAPER observation after the update

After the existing offline checks pass, remove only the reviewed stop request:

```powershell
Remove-Item '.\var\STOP_REQUESTED' -ErrorAction SilentlyContinue
.\scripts\windows\Start-PaperTrading.ps1
```

The emergency-disable file and risk locks remain in place. This starts supervision of
the execution worker and two read-only input processes; it does not authorize entries.
If you have already configured Telegram secrets locally and want delivery, explicitly use:

```powershell
.\scripts\windows\Start-PaperTrading.ps1 -Notifications
```

Use the following in a second PowerShell window for diagnostics:

```powershell
Set-Location 'C:\Users\Administrator\Desktop\tradercodex'
.\scripts\windows\Test-PaperTrading.ps1
```

Register logon startup only when the interactive launch is accepted. The repaired task
uses this same prepared launcher and environment. A secure Windows reboot still requires
interactive sign-in; this guide does not configure automatic Windows login.

## Remaining involvement

- **You:** install the one code update, keep the terminal session available, run the export,
  and transfer its ZIP. Keep secrets local. Later, approve concrete tested versions and
  any actual DEMO acceptance/deployment.
- **Codex:** inspect data, repair software, develop/test all strategy hypotheses, report
  failures, prepare reviewable evidence/configuration and minimize routine manual steps.
- **External evidence:** broker retention, historical session/timezone/fee facts and
  publisher access cannot be established by green unit tests. Codex first uses accessible
  broker/public evidence; any remaining broker-only question will be specific.

No real Windows/RDP/reboot acceptance or historical-download success is claimed by this
guide. Those operations have not been performed from this development session.
