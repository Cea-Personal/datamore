# Forex Factory implementation and acceptance report

Date: 2026-10-17. Scope: the six-step port proposed in
`FOREX_FACTORY_REUSE_REVIEW.md`, as a supplement to operator Stage 8. No Stage 9 work.

## Implemented and tested in sequence

| Step | Functionality | Validation before proceeding |
| --- | --- | --- |
| 1 — Contracts | Typed events, bounded uncertain times, snapshots, receipt timestamps, coverage scope, configuration and backfill results | 15 calendar tests passed |
| 2 — Parser | Adapted exported JSON/HTML logic and 37 deterministic historical cases; preserved values/IDs; strict offsets and DST handling; explicit empty-history declarations | 66 cumulative calendar tests passed |
| 3 — Storage/backfill | Immutable SQLite snapshots and audit; raw/normalized hash verification; crash-safe pacing; missing-week planning, partial failure and restart reuse; retrospective import | 76 cumulative calendar tests passed |
| 4 — Collection | Opt-in bounded public HTTP, no redirects/authentication/proxy credentials, size/compression bounds, persistent cooldowns/failure limit, explicit commands and continuous loop | 91 cumulative calendar tests passed |
| 5 — Intelligence | Read-only store adapter; optional worker/CLI integration; interval blackouts; exact receipt-time replay; preserved conflicts; calendar-only category scope | 201 selected integration/regression tests passed; subsequent full run 701 passed and 18 expected skips |
| 6 — Acceptance preparation | Rolling backfills, graceful shutdown, duplicate-instance protection, backup/restore, rotating JSON logs, Windows script/runbook and three opt-in native tests | 107 calendar tests passed; final complete suite 709 passed, 21 skipped |

Step 6's actual provider/Windows/Hetzner acceptance is **pending operator execution**.
The implementation and local acceptance preparation are complete; no real server
acceptance or source availability has been claimed.

## Final verification

- `pytest --cov=codex_trading --cov-report=term --cov-report=json:var/reviews/forex-factory-coverage.json -q`:
  **709 passed, 21 skipped** in 39.32 seconds; combined statement/branch coverage
  **89.53%** on macOS / CPython 3.12.7.
- Skips: 16 existing read-only MT5 cases, two existing demo-readiness cases, and
  three new explicitly configured Windows public-calendar cases.
- Ruff lint and formatting passed: 200 files checked/formatted; the supplied
  `exports/` reference snapshot is excluded from project formatting and unchanged.
- Strict mypy passed for 99 source files.
- Source distribution and wheel built successfully. The wheel was installed into
  an isolated directory and tested outside the checkout: the calendar CLI and
  console entry point passed, all 99 packaged Python files matched current source,
  and no `exports/` application was bundled.
- `uv lock --check --offline` passed with the existing 42-package lock. No runtime
  dependency was added. The normal editable development installation and direct
  calendar module/console checks also passed after installing build tooling.
- All Windows PowerShell scripts parsed successfully; no deployment action ran.
- `git diff --check` passed.

All calendar/provider responses in automated validation were synthetic or mocked,
and offline unit tests blocked real network connections. Package/build tooling was
downloaded separately for packaging verification; this is not a source integration
test. Tests did not connect to MT5, change account configuration, send Telegram
messages, submit/modify/close orders, deploy processes or activate scheduled tasks.

## Files added or updated by this supplement

- New `src/codex_trading/calendar/`: `models.py`, `parser.py`, `store.py`, `sync.py`,
  `collector.py`, `fundamental.py`, `cli.py`, `__init__.py`, `__main__.py`.
- New `tests/calendar/`: model/parser/exported-case/storage/backfill/collector/
  fundamental/acceptance tests; `tests/integration/test_calendar_windows.py`.
- New `config/forex-factory.json` (disabled),
  `config/intelligence.forex-factory.example.json` (explicit optional allowlist).
- New `scripts/windows/Start-Calendar.ps1`; updated initialization's offline test
  selection. Updated `tests/conftest.py`, CI selection and pytest marker registration
  keep public-source acceptance separate from MT5 acceptance and offline CI.
- Updated intelligence fact schemas and analysis to retain/validate event intervals
  and detect conflicting interval evidence. Updated intelligence CLI and trading
  worker for explicitly configured stored-calendar input; no HTTP in the worker.
- Updated structured log events, CLI entry-point metadata, reference-export lint
  exclusion, local-configuration ignore rule, README, architecture, milestones
  and project instructions. Added this report and `FOREX_FACTORY_INTEGRATION.md`.

Existing uncommitted project work was preserved. Matrades and the supplied export
were not modified, imported as an application, started, stopped or depended upon.

## Safety findings and limitations

Collection is disabled by default, has no broker/credential interface, and requires
both reviewed configuration and explicit network opt-in. The default production
intelligence policy and trading worker configuration remain unchanged. The source
allowlist example and worker calendar setting require an explicit operator choice.
Research outputs and the supplied export are never discovered by the runtime.

Historical downloads/imports are retrospective schedules, not verified historical
vintages. Imports cannot backdate discovery. Missing fields remain unknown; release
values not retained by an old archive cannot be reconstructed by this port.
Without provider IDs, matching an event across changed calendar dates cannot be
established; new complete-week observations replace the old week view.

Coverage verification requires an operator-confirmed unfiltered source scope and
timezone. Current endpoint policy and historical full-week/filter declarations
provide bounded source coverage evidence, not proof that a publisher has captured
every relevant development. The weekly export alone cannot guarantee the next
24 hours near its week boundary. Missing future coverage remains blocked.

Calendar availability never establishes central-bank-release, geopolitical,
general-market, sentiment or cryptocurrency-news coverage. Those collectors remain
separate work. No strategy profitability or win probability is established here.
LIVE remains disabled; no strategy approval or hard risk limit was changed.

Hash checks detect archive inconsistencies, not malicious rewriting of both data
and hashes by an actor with filesystem access. Native provider access, HTML changes,
Windows locking, RDP disconnect, reboot and supervision behavior require separate
operator acceptance. The collector does not bypass a provider's access restrictions.

## Operator steps before activation

1. Follow `FOREX_FACTORY_INTEGRATION.md` to create and review a separate local
   Windows configuration. Verify timezone, unfiltered USD/EUR/ALL scope and provider
   access/usage conditions. Keep the trading emergency-disable capability active.
2. Run the offline calendar tests, then the three explicit Windows calendar
   acceptance cases. Respect existing cooldowns. Record three real passes; skips
   or failures do not establish readiness.
3. Review legacy archives before accepting retrospective coverage; choose the
   required historical interval or rolling lookback. Inspect gaps and source health.
4. Verify restart, interruption, backup/recovery and source freshness on Hetzner.
   No calendar startup task or Windows service has been registered automatically.
5. Only after acceptance, explicitly connect stored calendar evidence to a reviewed
   intelligence/worker configuration. Broader news requirements and all existing
   strategy, assurance, portfolio-risk and execution gates must still pass.
