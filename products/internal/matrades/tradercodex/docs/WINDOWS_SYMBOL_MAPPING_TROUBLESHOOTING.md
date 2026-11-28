# Symbol discovery: exclude shares and recognize USD-denominated gold and Bitcoin

The operator's 2026-10-19 output showed EURUSD plus twelve EUR-denominated shares
as EURUSD candidates, no XAUUSD-compatible candidate, and null effective symbol
overrides. This is a product identity/configuration failure before quote checks.
It does not establish that the timestamp correction has succeeded or failed.

A subsequent operator catalog observation at `2026-10-19T22:14:59.691834+00:00`
identified the existing demo terminal's gold product as `XAUUSD`, description
`Gold (Spot)`, folder `Metals\XAUUSD`, base/profit/margin currencies all `USD`,
calculation mode `4`, and `custom: false`. Contract size was `100`, tick size
`0.01`, and volume min/max/step were `0.01 / 500 / 0.01`. This proves why the
previous base-currency-only gold rule rejected that product; it is not a price,
history, trading-session or execution acceptance result.

On `2026-10-20` the operator supplied a successful gold mapping, clock status
`WITHIN_CLOCK_BOUNDS` and fresh quote from a terminal identifying its broker as
`Octa Markets Incorporated`. The account's current demo/real trade mode was not
established by that output. The subsequent catalog observation at
`2026-10-20T08:39:22.340668+00:00` showed standard `BTCUSD`, description `Bitcoin`,
folder `Crypto\BTCUSD`, USD base/profit/margin currencies, calculation mode `4`,
`custom: false`, contract size `1`, tick size `0.01`, and volume min/max/step
`0.01 / 500 / 0.01`. It also listed Bitcoin Cash, daily-expiring variants and ETFs.

## Corrected product discovery

Currency metadata alone is insufficient: a share can have EUR base currency and
USD profit currency. The adapter now also checks the official contract calculation
mode, rejects custom symbols, and requires an identifiable instrument name/alias.
EURUSD must be a forex product; shares, futures and incompatible CFD modes cannot
be selected by an override. Broker prefixes/suffixes and pair separators remain
supported. Gold normally requires XAU/GOLD base and USD profit currency. A narrow
alternative recognizes the observed USD-denominated spot-gold profile: exact name
`XAUUSD`, description `Gold (Spot)`, folder `Metals\XAUUSD`, calculation mode `4`,
and USD base/profit/margin currencies, with custom symbols still rejected. Missing
or conflicting fields remain incompatible. USD/USD alone and a GOLD-like name
are insufficient. The same narrow alternative now recognizes the observed Bitcoin
profile: exact `BTCUSD` name, `Bitcoin` description, `Crypto\BTCUSD` folder,
calculation mode `4`, USD base/profit/margin and explicit `custom: false`.
Other USD-denominated profiles require separate inspection. `BTCUSD.Daily` is
excluded even if a future catalog changes its base currency to BTC/XBT. Bitcoin
Cash, ETFs and stablecoin pairs do not become BTCUSD merely because a catalog
search returns their descriptions.

The mapping preserves the broker's `base_currency: USD`. Contract/tick/volume values
are read from the broker and validated by the existing specification schema; none
are replaced with assumed forex lot sizes. Catalog and fresh `symbol_info` records
must both pass the same identity check. Multiple compatible products still require
an explicit override; an override cannot bypass this check.

The SDK's calculation modes and currency fields are documented in the
[MetaQuotes symbol properties reference](https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants).
Synthetic responses now include calculation mode and custom-symbol flags so tests
exercise the native distinction instead of assuming that every EUR/USD record is FX.

## 1. Apply the update

With the worker stopped and the intended MT5 demo terminal already open, copy
`codex-mt5-usd-contracts-fix.zip` into the Windows project root. This cumulative
patch includes the earlier gold and discovery fixes:

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
Expand-Archive -LiteralPath '.\codex-mt5-usd-contracts-fix.zip' -DestinationPath '.' -Force

# Verify the updated files were extracted, then load this project's source
# for diagnostics in this PowerShell window, independent of an older installation.
if (-not (Select-String -LiteralPath '.\src\codex_trading\mt5\diagnostics.py' -SimpleMatch 'mt5-catalog' -Quiet)) {
    throw 'The updated files were not extracted into this project. Stop here.'
}
$env:PYTHONPATH = (Resolve-Path '.\src').Path
.\.venv\Scripts\python.exe -c "import codex_trading.cli as c; print(c.__file__)"
.\.venv\Scripts\python.exe -m codex_trading --help
.\.venv\Scripts\python.exe -m pytest -m 'not integration and not calendar_integration' -q
```

The printed module must be this project's `src\codex_trading\cli.py`, and help must
list `mt5-catalog` and `--search`. If the source-content check fails, extraction is
missing, incomplete or targeted at another folder. If the source has the command but
Python's help does not, Python was loading an older installed copy. Pytest's configured
`pythonpath = ["src"]` can make tests pass even while the ordinary CLI loads that
older installation. The explicit process-level `PYTHONPATH` above resolves this for
diagnostics in the current console; it does not update a scheduled task or reinstall
the package. Do not resume worker deployment on that basis.

Continue only if these source checks and offline tests pass. This update does not
replace `.env.windows`, change time limits, activate strategies, change accounts or
submit broker orders.

## 2. Prove the effective EURUSD override in the current console

The exact broker name `EURUSD` was present in the operator's observed catalog.
In the same PowerShell window used to run diagnostics:

```powershell
$env:CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES = '{"EURUSD":"EURUSD"}'
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-clock --symbol EURUSD
```

Require `configured_override: "EURUSD"`, a forex-compatible candidate, and
`WITHIN_CLOCK_BOUNDS` after the previously declared time profile. Process settings
override dotenv values. This assignment is temporary for this console and children;
it does not configure scheduled tasks or future sessions. A value that remains null
means the command was run in another context, the updated command was not used, or
the variable did not reach that Python process. Do not print or share the full env.

Once the intended complete symbol map is established, save a single JSON override
line in `.env.windows`. Keep one copy of the key and use names from actual discovery.
The dotenv parser regression test checks the previously documented quoted JSON format.

## 3. Verify the observed gold profile

```powershell
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-catalog --search "XAUUSD"
```

This reads the existing broker catalog and returns only allowlisted product metadata:
name, description, broker product folder, currencies, calculation/trade modes, selection
state, contract/tick size and volume bounds. It never calls `symbol_select`, so it can
inspect unavailable/unselected products without changing Market Watch. The `path` field
is the broker's product folder, not the Windows terminal executable path.

For the observed spot-gold row, require `compatible_instruments: ["XAUUSD"]`.
`compatible_instruments: []` means a catalog match remains unapproved for mapping.
Gold shares, futures and a spot gold CFD are not interchangeable. Inspect and retain
the actual row before selecting a name or changing supported metadata assumptions.
No matches means this search found no gold-related product; do not invent GOLD/XAUUSD.
Output is capped at 200 matches, with total/truncation indicators. Literal name,
description and folder search terms are bounded; invalid input fails before connection.
The diagnostic omits account identities, credentials, positions and balances.

The same native initialization caveat applies as to all diagnostics: keep the
configured terminal already running on the intended existing account. No login,
account switching or order operation is exposed by this command.

Set the two observed names in the same console and check current data:

```powershell
$env:CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES = '{"EURUSD":"EURUSD","XAUUSD":"XAUUSD"}'
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-clock --symbol XAUUSD
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-spec --symbol XAUUSD
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-quote --symbol XAUUSD
```

Require the configured override `XAUUSD`, clock status `WITHIN_CLOCK_BOUNDS`,
broker contract specifications consistent with the current terminal, and a fresh
valid bid/ask response. Stale, future, excessively wide or unavailable quotes still
fail; never relax those policies to obtain a pass. A diagnostic result with
`executable: false` or `trading_enabled: false` is intentional. Session availability
may remain unknown until a separately verified broker schedule is configured.

## 4. Verify the observed Bitcoin profile

```powershell
$env:CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES = '{"EURUSD":"EURUSD","XAUUSD":"XAUUSD","BTCUSD":"BTCUSD"}'
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-catalog --search "BTC,XBT,BITCOIN"
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-clock --symbol BTCUSD
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-spec --symbol BTCUSD
.\.venv\Scripts\python.exe -m codex_trading --env-file .env.windows mt5-quote --symbol BTCUSD
```

For the supplied catalog, require only standard `BTCUSD` to have
`compatible_instruments: ["BTCUSD"]`. `BTCUSD.Daily`, BCH products and Bitcoin
ETFs must retain empty compatibility lists. Require the configured override
`BTCUSD`, clock status `WITHIN_CLOCK_BOUNDS`, and fresh valid bid/ask data. The
reported Bitcoin contract size must be read from the broker (observed `1`),
independently of gold's observed `100`. A fixed common lot size is not substituted.

These process environment settings apply only to the current console and its child
processes. Save the verified complete override map in `.env.windows` for subsequent
sessions; never copy credentials into diagnostic output. The source-path override
also remains console-local; updating a scheduled worker's installed package is a
separate deployment step.

The catalog does not establish account trade mode or broker timezone/DST policy.
The earlier time reference naming MetaQuotes must be reconciled with the intended
broker by the operator before relying on future unattended operation; no timezone
or account settings are changed by this fix. Successful observed normalization
validates that sample only. Verify demo status separately before any future
execution acceptance work; these tests remain read-only on either account type.

## 5. Verify only the available scope

While gold is unresolved, EURUSD can be explicitly tested without discarding account
health or exposure checks:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/integration/test_mt5_windows.py --mt5-integration --mt5-env-file .env.windows --mt5-symbols EURUSD -vv -ra --tb=short --no-showlocals
```

The target is 12 passes for this one-instrument scope. Skips remain pending; this is
neither gold acceptance nor full three-instrument acceptance. After gold is actually
identified and its quote/history diagnostics succeed, run the original two-instrument
scope and require 14 passes:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/integration/test_mt5_windows.py --mt5-integration --mt5-env-file .env.windows --mt5-symbols EURUSD,XAUUSD -vv -ra --tb=short --no-showlocals
```

The earlier MetaQuotes account did not offer BTCUSD. The current broker catalog
does. Once the three instruments pass their mapping and current-data checks, run
the complete 16-case suite:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/integration/test_mt5_windows.py --mt5-integration --mt5-env-file .env.windows --mt5-symbols EURUSD,XAUUSD,BTCUSD -vv -ra --tb=short --no-showlocals
```

Require 16 passes. Skips remain unverified, including market-closed/stale-feed or
missing-history skips. Test selection does not change the production worker's
instrument list, activate a strategy, or grant execution permission.

The cumulative update passed 858 offline tests, with 21 external integration cases
deselected. Ruff checks and formatting passed, and strict mypy passed for 100 source
files. Collecting the complete native suite confirmed 16 cases. The Bitcoin extension
adds 43 regression cases to the previously passing 815-test gold update: it replays
the 11-row supplied catalog, checks the independent contract specifications, and
tests missing/conflicting identity fields, forbidden overrides, ambiguous matches,
symbol-info changes and stale quotes. Earlier discovery/gold rejection tests remain
unchanged and passing. All development broker validation uses mocked MT5. Actual
Windows quote/history acceptance for the full suite remains pending operator tests;
no real infrastructure result is claimed by this update.
