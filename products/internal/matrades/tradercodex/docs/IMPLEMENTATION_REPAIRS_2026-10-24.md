# Implementation repairs and historical-data handoff — 24 October 2026

This follows `IMPLEMENTATION_AUDIT_2026-10-24.md`. It repairs confirmed defects and adds
a controlled research intake. It does **not** declare the autonomous trading goal complete.
No broker connection, broker mutation, deployment or Telegram delivery was performed.

## What changed

| Audit item | Repair | Remaining acceptance or evidence |
|---|---|---|
| A01 | Shared outward tick-grid normalization; Decimal rule geometry avoids floating-point extra ticks. Runtime selection, independent assurance and historical replay share the normalization. R/R is revalidated. | Actual contract observations and strategy validation remain required. |
| A02 | Normal execution cycles consume account/config/code-bound prepared analysis. History downloads and analysis run in a separate read-only process. Interval-filtered catalog queries load only relevant Parquet chunks, verifying selected content. | Real three-instrument analysis latency and the five-second entry budget need Windows measurements. Late setups remain rejected. Background collection is serial; no measured speed claim is made. |
| A03 | Management runs before portfolio valuation. Position failures are isolated. Reconciliation failure persists an entry lock and suspends scanning while other known positions receive management turns. | Genuine account/ownership, fresh quotes and broker protective orders remain mandatory. Disconnected MT5 cannot execute a protective action. |
| A04 | Full management requests/results and pre-submission baselines are persisted. DEMO closes settle only from matching broker deals and position volumes; P&L includes broker-confirmed fees, swap and commission. Inconsistent DONE/partial responses stay unknown until proven. PAPER exits settle atomically with their attempt journal. | Native partial-fill/protection acceptance remains opt-in on Windows DEMO. |
| A05 | New management intents have unique broker comments. Restart reconciliation resolves provable closes and stop modifications without resending. Proven simulated PAPER outcomes can complete an interrupted atomic settlement once. | Legacy attempts lacking a baseline/result or insufficient broker evidence remain locked for investigation. Resolution does not clear persistent entry risk locks. |
| A06 | Known UTC intraday grid traversal handles spring/autumn DST closures. Raw ambiguous/nonexistent broker timestamps still fail closed. Coarse-grid flooring projects known UTC instants without misclassifying a fold as an unknown raw timestamp. | The configured broker timestamp interpretation still needs correct broker evidence; this code does not certify historical DST policy. |
| A07 | Historical sample dates no longer force false protocol backdating. The research runner freezes actual registration time, code, rules, policy and chronological partitions before candle evaluation, and refuses a changed or already-attempted experiment. | Prior holdout access defaults to UNKNOWN. Such retrospective research cannot become admissible validation merely by producing good statistics. |
| A08 | Version 2 catalogs retain immutable collection/policy generations and support as-of selection. Existing version 1 catalogs migrate transactionally; old receipt generations remain readable. | Back up catalogs with their Parquet files before migration. Rollback to old code requires compatible state. |
| A09 | Fixed 18-case register/run commands reuse the six existing strategy families and verifier. Every case records results or specific missing-input reasons; no activation path is added. | No real broker dataset has been handed to this checkout. No new profitability result or approved strategy is claimed. |
| A10 | Explicit bounded/resumable Windows collection, manifest/hash-checked ZIP export, secure offline import, and per-cutoff fundamental replay resolution. Historical receipts are preserved. | The operator must transfer the generated archive. This is file access, not an authenticated always-on connection to the Windows server. |
| A11 | A separate background queue performs narrow recent-gap rechecks, at most one per turn, with durable cooldowns and three attempts per gap. Source ambiguity remains explicit. | Date-valid historical sessions, renewed verified costs/slippage evidence, and adequate warmup coverage remain unresolved. No schedule validity or verified-cost flag was extended by this repair. |
| A12 | Existing source failures, pacing and category separation remain intact. The export preserves available historical news/calendar receipts rather than relabeling new backfills as past evidence. | BLS/Forexfactory historical access denials are not repaired or bypassed. A permitted accessible employment source and historical calendar coverage still require investigation. No unverified replacement was enabled. |
| A13 | Prepared PAPER startup carries an explicit notification opt-in. Qualified setup alerts are queued only after assurance and risk pass, with strategy/version, direction, entry, SL/TP, expiry and evidence reference. Expired setup notices are suppressed. | Telegram secrets stay local; actual delivery has not been tested. Queued notification is not proof of delivery or order execution. |
| A14 | Both source collection and analysis inputs have independent process polling, durable restart budgets, backoff, health and bounded graceful shutdown. Their recovery does not clear source cooldowns or execution locks. | Native Windows process/crash/network acceptance remains pending. Component process supervision is distinct from feed freshness. |
| A15 | The Windows logon task invokes the same prepared PAPER PowerShell launcher, with its source-path setup, environment, source collectors and explicit notification option. It no longer uses the unbound default worker configuration. | RDP disconnect, reboot/logon and MT5 restart acceptance remain pending. No Session 0 service or automatic login was configured. |
| A16 | Partial-exit thresholds use confirmed management observations; short trailing stops use consistent outward rounding. PAPER costs use the approved itemized model and quote sides, rather than charging the entire reserved risk allowance as a fee. Virtual margin level updates with virtual equity/margin. | OHLC next-open replay and live quote management retain execution-approximation differences. Approved strategies still use market-next-open entries; pending-order serialization is not an approved pending-entry strategy pipeline. |

The original eleven audit probes intentionally asserted faulty behavior. They remain
historical artifacts; the normal test suite now contains regression cases asserting the
repaired behavior. Do not treat the old probes as the acceptance suite for this release.

## Code paths

- `strategies/geometry.py`, `rules.py`, `selection.py`, `verification.py` and
  `assurance/engine.py`: shared protective geometry and historical/runtime checks.
- `mt5/history.py`, `timebase.py`, `quality.py`, `intelligence/data.py`: immutable,
  bounded, integrity-checked history and UTC-aware grid traversal.
- `execution/analysis.py`, `worker.py`, `management.py`, `engine.py`, `models.py`,
  `native.py`, `paper.py`, `store.py`, `portfolio/store.py`: independent inputs,
  protection, intent/result recovery, actual fill accounting and persistent lock reporting.
- `operations/analysis_worker.py`, `sidecar.py`, `prepared.py`, `paper_start.py`,
  `supervisor.py`, `monitoring.py`, `telegram.py`: one supervised prepared operating path.
- `operations/research_data.py`, `strategies/replay.py`, `strategies/research.py`:
  archive intake, receipt-preserving evidence and a fixed research batch.
- `scripts/windows/Export-ResearchData.ps1`, `Start-PaperTrading.ps1`,
  `Register-TradingTask.ps1`: operator collection, notification opt-in and unified startup.

All Python paths above are relative to `src/codex_trading/`.

## Manual handoff

Follow `WINDOWS_RESEARCH_DATA_ACCESS.md`. Install one consolidated code update in the
existing Windows root, keep MT5 open in the same user session, and run:

```powershell
.\scripts\windows\Export-ResearchData.ps1
```

Copy the printed ZIP to the Mac through a dedicated redirected Remote Desktop folder,
or attach it here. No SSH, credentials in chat, terminal account switch or strategy
selection is required from the operator. If a timeframe has no usable history or ambiguous
timestamps, its failure stays visible while other acquired data can still be exported.
Authentication, identity and storage failures remain fatal rather than producing a
misidentified or corrupted export.

Codex can then inspect the real coverage, run justified research and prepare concrete
reviewable versions. A source or broker fact that cannot be verified remains unavailable.
The operator's later approval is for actual tested versions and operating acceptance.

## Validation scope

The machine-readable validation record and JUnit output accompany the repair report under
`research/output/implementation-repairs-2026-10-24/`. They record the final offline suite,
Ruff/format checks, strict mypy, package build and installed-wheel checks. Windows terminal,
PowerShell, RDP, reboot and DEMO order acceptance are explicitly **NOT RUN** here.

New cases cover non-round bracket geometry, both DST transitions, earlier archive
generations, version-1 migration, bounded/resumable downloads, malformed historical
inputs, partial and unknown closes, atomic PAPER recovery, stale prepared analysis,
per-position isolation with a persistent entry lock, process crash budgets, notification
opt-in/expiry/redaction, archive tampering/path attacks and frozen 18-case research.

LIVE remains disabled. Existing account binding, strategy permissions, protective rules,
risk limits, emergency files and publisher failure controls remain authoritative.
