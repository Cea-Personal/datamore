"""Content-addressed research artifacts and an append-only SQLite audit index."""

import hashlib
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from codex_trading.strategies.evidence import evidence_issues
from codex_trading.strategies.models import SelectionResult, StrategyManifest, StrategyValidation


def save_artifact(
    result: SelectionResult | StrategyValidation, manifest: StrategyManifest, root: Path
) -> Path:
    payload = result.model_dump_json(indent=2)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    root.mkdir(parents=True, exist_ok=True)
    directory = root / digest
    if isinstance(result, StrategyValidation):
        text = validation_markdown(result)
    else:
        text = (
            "# Strategy selection\n\nCandidates are observations requiring "
            "assurance and risk review.\n\n"
        )
        text += f"As of: {result.as_of.isoformat()}\n\n"
        for candidate in result.candidates:
            text += (
                f"- {candidate.symbol} {candidate.strategy_id}@{candidate.strategy_version}: "
                f"{candidate.direction}; entry {candidate.entry:g}, stop {candidate.stop_loss:g}, "
                f"target {candidate.targets[-1]:g}, R/R {candidate.reward_risk:g}; "
                f"expires {candidate.expires_at.isoformat()}; research={candidate.research_only}.\n"
            )
        text += "\nRejected:\n\n"
        for key, reasons in result.rejections.items():
            text += f"- {key}: {', '.join(reasons)}\n"
    if directory.exists():
        if (directory / "report.json").read_text(encoding="utf-8") != payload:
            raise ValueError("artifact identity collision")
    else:
        with TemporaryDirectory(dir=root, prefix=".writing-") as temporary:
            stage = Path(temporary) / "artifact"
            stage.mkdir()
            (stage / "report.json").write_text(payload, encoding="utf-8")
            (stage / "report.md").write_text(text, encoding="utf-8")
            stage.rename(directory)
    manifest_payload = manifest.model_dump_json()
    manifest_digest = hashlib.sha256(manifest_payload.encode()).hexdigest()
    with sqlite3.connect(root / "audit.sqlite") as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS manifests (sha256 TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS artifacts (
                sha256 TEXT PRIMARY KEY, manifest_sha256 TEXT NOT NULL REFERENCES manifests(sha256),
                kind TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS manifests_no_update BEFORE UPDATE ON manifests BEGIN
                SELECT RAISE(ABORT, 'append-only manifests'); END;
            CREATE TRIGGER IF NOT EXISTS manifests_no_delete BEFORE DELETE ON manifests BEGIN
                SELECT RAISE(ABORT, 'append-only manifests'); END;
            CREATE TRIGGER IF NOT EXISTS artifacts_no_update BEFORE UPDATE ON artifacts BEGIN
                SELECT RAISE(ABORT, 'append-only artifacts'); END;
            CREATE TRIGGER IF NOT EXISTS artifacts_no_delete BEFORE DELETE ON artifacts BEGIN
                SELECT RAISE(ABORT, 'append-only artifacts'); END;
        """)
        existing = db.execute(
            "SELECT manifest_sha256 FROM artifacts WHERE sha256=?", (digest,)
        ).fetchone()
        if existing is not None and existing[0] != manifest_digest:
            raise ValueError("artifact reused with different manifest")
        db.execute(
            "INSERT OR IGNORE INTO manifests VALUES (?,?)", (manifest_digest, manifest_payload)
        )
        db.execute(
            "INSERT OR IGNORE INTO artifacts VALUES (?,?,?,?)",
            (digest, manifest_digest, type(result).__name__, payload),
        )
    return directory


def validation_markdown(report: StrategyValidation) -> str:
    text = (
        f"# Strategy verification: {report.strategy_id}@{report.strategy_version}\n\n"
        f"Instrument: {report.symbol}. Collected: {report.created_at.isoformat()}. "
        f"Expires: {report.expires_at.isoformat()}.\n\n"
        f"Evidence hash: {report.report_sha256}. Data hash: {report.data_sha256}.\n\n"
        f"Provider: {report.data_provider}. Code/dependencies: {report.code_sha256}.\n\n"
        f"Reliable: {report.reliable}. Criteria passed: {report.passed}. "
        "This report does not activate a strategy or establish a future win probability.\n\n"
        "| Period | Trades | Observed win rate | Net expectancy | Profit factor | Drawdown |\n"
        "|---|---:|---:|---:|---:|---:|\n"
    )
    for name, window in (
        ("Development", report.development),
        ("Out of sample", report.out_of_sample),
        *((f"Walk forward {i + 1}", w) for i, w in enumerate(report.walk_forward)),
    ):
        m = window.metrics
        text += (
            f"| {name} | {m.trades} | {m.win_rate} | {m.net_expectancy} | "
            f"{m.profit_factor} | {m.max_drawdown_fraction:.6g} |\n"
        )
    text += "\nEvidence limitations and failed criteria:\n\n"
    text += (
        "".join(f"- {reason}\n" for reason in evidence_issues(report))
        or "- None detected under declared assumptions.\n"
    )
    text += "\nExecution assumptions:\n\n" + "".join(f"- {item}\n" for item in report.limitations)
    return text
