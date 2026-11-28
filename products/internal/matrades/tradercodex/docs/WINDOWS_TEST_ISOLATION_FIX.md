# Fix the PAPER unit-test account mismatch

This fix is included in the consolidated current code bundle. See the
[current installation guide](WINDOWS_CURRENT_INSTALLATION.md); do not replay this old
patch after installing that bundle.

The failing unit fixture copied operator-owned `config/worker.json`, `portfolio.json`
and `assurance.json`, then supplied its synthetic account. On a configured deployment,
the account-rebinding guard correctly rejected that mismatch. The same fixture is used
by PAPER startup and diagnostic unit tests, so several tests could fail together.

The test fixture now builds its own model-based policies and draft registry, and reads
a fixed, explicitly synthetic test evidence file under `tests/fixtures/`. It never
copies the deployed configuration. Regression tests prohibit access to the operator
configuration directory and verify that account/server mismatches in all three policy
files remain rejected. Production trading code and account protections are unchanged.

## Apply to the existing Windows project

Copy `tradercodex-test-isolation-2026-10-22.zip` directly into
`C:\Users\Administrator\desktop\tradercodex`, then use PowerShell:

```powershell
Set-Location 'C:\Users\Administrator\desktop\tradercodex'
Expand-Archive '.\tradercodex-test-isolation-2026-10-22.zip' -DestinationPath '.' -Force
.\.venv\Scripts\python.exe -m pytest -q -m 'not integration and not calendar_integration'
```

The patch contains test files and this guide only. No dependency reinstall, environment
recreation, account rebinding, configuration reset or database deletion is needed.
Keep the trading stack stopped until offline acceptance passes. After it passes, resume
the [source-recovery guide](WINDOWS_SOURCE_RECOVERY_2026-10-22.md) at Forex Factory recovery.

Windows acceptance is still an operator check. If a test fails, share its test name,
traceback and final pytest summary without credentials; do not change real account hashes
to match the test account. A genuine mismatch during initialization must remain blocked.

Development verification: the original failure was reproduced using a bound synthetic
deployment configuration in a temporary directory. After the correction, 31 affected
preparation/startup/diagnostic tests passed, followed by 966 offline tests passing with
21 external integration cases deselected. Ruff lint and formatting passed. No Windows
broker session was contacted and no production trading code was changed for this fix.
