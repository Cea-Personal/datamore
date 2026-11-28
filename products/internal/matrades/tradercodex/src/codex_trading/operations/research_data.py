"""Explicit read-only collection and immutable offline research intake.

No listener, remote login, native mutation transport or executable quote export.
Only validated history, public evidence, contract facts and redacted metadata leave Windows.
"""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from collections.abc import Sequence
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import Field

from codex_trading.config import Settings
from codex_trading.execution.worker import FRAMES, WorkerConfig, load_json
from codex_trading.intelligence.models import FundamentalBundle
from codex_trading.models import Digest, Model, Symbol, UtcTime, as_utc
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.history import (
    HistoryManifest,
    HistoryStore,
    HistorySynchronizer,
    uncovered_intervals,
)
from codex_trading.operations.filesystem import filesystem_path
from codex_trading.operations.lock import ProcessLock
from codex_trading.operations.prepared import prepared_environment
from codex_trading.strategies.replay import FundamentalSnapshot

MAX_BYTES = 4_000_000_000
MAX_FILES = 50_000


class ResearchArchive(Model):
    schema_version: int = Field(default=1, ge=1, le=1)
    purpose: str = "OFFLINE_RESEARCH_ONLY_NOT_EXECUTION"
    collected_at: UtcTime
    requested_start: UtcTime
    requested_end: UtcTime
    account_ref: Digest
    server_ref: Digest
    files: dict[str, Digest]
    incomplete_inputs: tuple[str, ...]
    credentials_included: bool = False


def file_digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def export_archive(
    store: HistoryStore,
    account_ref: str,
    server_ref: str,
    start: datetime,
    end: datetime,
    collected_at: datetime,
    output: Path,
    *,
    observations: dict[str, Any] | None = None,
    fundamentals: Sequence[dict[str, Any]] = (),
    issues: Sequence[str] = (),
) -> Path:
    """Export an explicit market interval, never a project/configuration directory."""
    start, end, collected_at = as_utc(start), as_utc(end), as_utc(collected_at)
    if not start < end <= collected_at or output.exists():
        raise ValueError("closed interval and new archive destination required")
    output.parent.mkdir(parents=True, exist_ok=True)
    missing: list[str] = list(issues)
    output_tmp = output.with_suffix(".partial")
    if output_tmp.exists():
        raise ValueError("archive construction already in progress")
    hashes: dict[str, str] = {}
    try:
        with zipfile.ZipFile(output_tmp, "x", compression=zipfile.ZIP_DEFLATED) as archive:

            def write(name: str, data: bytes) -> None:
                hashes[name] = hashlib.sha256(data).hexdigest()
                archive.writestr(name, data)

            metadata: list[dict[str, Any]] = []
            for symbol in Symbol:
                for timeframe in FRAMES:
                    manifests = store.manifests(
                        account_ref,
                        symbol,
                        timeframe,
                        window=(start, end),
                        as_of=collected_at,
                        verify=False,
                        all_generations=True,
                    )
                    if uncovered_intervals(
                        start, end, [(m.interval_start, m.interval_end) for m in manifests]
                    ):
                        missing.append(
                            symbol.value + ":" + timeframe.value + ":REQUEST_COVERAGE_MISSING"
                        )
                    for m in manifests:
                        if m.server_ref != server_ref:
                            raise ValueError("mixed broker server history")
                        store.read(m)  # Verify selected content before sharing.
                        if m.completeness.value != "COMPLETE":
                            missing.append(
                                symbol.value + ":" + timeframe.value + ":" + m.completeness.value
                            )
                        name = (
                            f"history/{m.account_ref}/{symbol.value}/{timeframe.value}/"
                            + m.parquet_file
                        )
                        path = (
                            store.root
                            / m.account_ref
                            / symbol.value
                            / timeframe.value
                            / m.parquet_file
                        )
                        write(name, path.read_bytes())
                        metadata.append(m.model_dump(mode="json"))
            write("history-manifests.json", json.dumps(metadata, allow_nan=False).encode())
            # Caller passes normalized DTOs only, never raw settings or environment.
            write("observations.json", json.dumps(observations or {}, allow_nan=False).encode())
            write("fundamentals.json", json.dumps(list(fundamentals), allow_nan=False).encode())
            manifest = ResearchArchive(
                collected_at=collected_at,
                requested_start=start,
                requested_end=end,
                account_ref=account_ref,
                server_ref=server_ref,
                files=hashes,
                incomplete_inputs=tuple(sorted(set(missing))),
            )
            archive.writestr("manifest.json", manifest.model_dump_json())
        os.replace(output_tmp, output)
    finally:
        output_tmp.unlink(missing_ok=True)
    return output


def inspect_archive(path: Path) -> ResearchArchive:
    """Validate size, paths, schema, allowlisted members and content before extraction."""
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        names = [i.filename for i in infos]
        if (
            len(infos) > MAX_FILES
            or len(names) != len(set(names))
            or sum(i.file_size for i in infos) > MAX_BYTES
            or "manifest.json" not in names
        ):
            raise ValueError("invalid archive limits or duplicate members")
        for info in infos:
            member = PurePosixPath(info.filename)
            if (
                member.is_absolute()
                or ".." in member.parts
                or "\\" in info.filename
                or ":" in info.filename
                or info.is_dir()
                or (info.external_attr >> 16) & 0o170000 == 0o120000
            ):
                raise ValueError("unsafe archive member")
        if archive.getinfo("manifest.json").file_size > 20_000_000:
            raise ValueError("manifest too large")
        manifest = ResearchArchive.model_validate_json(archive.read("manifest.json"))
        if (
            manifest.credentials_included
            or manifest.purpose != "OFFLINE_RESEARCH_ONLY_NOT_EXECUTION"
        ):
            raise ValueError("unsupported archive purpose")
        if set(names) != {"manifest.json", *manifest.files}:
            raise ValueError("unlisted archive member")
        for name, expected in manifest.files.items():
            allowed = name in {"history-manifests.json", "observations.json", "fundamentals.json"}
            if name.startswith("history/"):
                parts = PurePosixPath(name).parts
                allowed = (
                    len(parts) == 5
                    and parts[1] == manifest.account_ref
                    and parts[2] in {s.value for s in Symbol}
                    and parts[3] in {tf.value for tf in FRAMES}
                    and len(parts[4]) == 40
                    and parts[4].endswith(".parquet")
                    and all(c in "0123456789abcdef" for c in parts[4][:-8])
                )
            if not allowed:
                raise ValueError("non-research member denied")
            h = hashlib.sha256()
            with archive.open(name) as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    h.update(block)
            if h.hexdigest() != expected:
                raise ValueError("archive integrity mismatch")
        return manifest


def import_archive(path: Path, research_root: Path) -> Path:
    """Install an immutable dataset under research output, never runtime market/config paths."""
    manifest = inspect_archive(path)
    identity = file_digest(path)
    parent = filesystem_path(research_root) / "intake"
    if parent.is_symlink():
        raise ValueError("unsafe research intake path")
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / identity
    if target.exists():
        raise ValueError("dataset already imported; use its existing immutable directory")
    temporary = Path(tempfile.mkdtemp(prefix=".intake-", dir=parent))
    try:
        with zipfile.ZipFile(path) as archive:
            # All paths and hashes were checked; do not use ZipFile.extractall.
            for name in ("manifest.json", *manifest.files):
                destination = temporary / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as source, destination.open("xb") as out:
                    shutil.copyfileobj(source, out)
                if name in manifest.files and file_digest(destination) != manifest.files[name]:
                    raise ValueError("archive changed during intake")
        items = json.loads((temporary / "history-manifests.json").read_text())
        for payload in json.loads((temporary / "fundamentals.json").read_text()):
            FundamentalSnapshot.model_validate(payload)
        expected_parquet: set[str] = set()
        store = HistoryStore(temporary / "history")
        for payload in items:
            m = HistoryManifest.model_validate(payload)
            if m.account_ref != manifest.account_ref or m.server_ref != manifest.server_ref:
                raise ValueError("manifest account mismatch")
            name = (
                f"history/{m.account_ref}/{m.mapping.symbol.value}/{m.timeframe.value}/"
                + m.parquet_file
            )
            if name in expected_parquet or m.collected_at > manifest.collected_at:
                raise ValueError("duplicate or future collection manifest")
            expected_parquet.add(name)
            store.read(m)
            directory = store._series(m.account_ref, m.mapping.symbol, m.timeframe)
            db = store._catalog(directory)
            try:
                with db:
                    db.execute(
                        "INSERT INTO chunks VALUES(?,?,?,?,?,?)",
                        (
                            m.interval_start.isoformat(),
                            m.interval_end.isoformat(),
                            m.collected_at.isoformat(),
                            m.policy_sha256,
                            m.parquet_file,
                            m.model_dump_json(),
                        ),
                    )
            finally:
                db.close()
        if expected_parquet != {name for name in manifest.files if name.startswith("history/")}:
            raise ValueError("unreferenced or missing market data")
        os.replace(temporary, target)
        return target
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def collect_history(
    config: WorkerConfig, settings: Settings, days: int, budget: int
) -> dict[str, Any]:
    """Bounded/resumable reads in a separate research cache, preserving operator state."""
    from codex_trading.mt5.schemas import Timeframe
    from codex_trading.mt5.timebase import BrokerTimeBasis

    basis = BrokerTimeBasis(settings.mt5.read_only.broker_time_zone)
    anchor = settings.mt5.read_only.bar_anchors.get(Timeframe.D1)
    if anchor is None:
        raise ValueError("prepared broker D1 anchor required")
    end = basis.floor(datetime.now(UTC), anchor, Timeframe.D1.duration)
    start = basis.advance(end, -timedelta(days=days))
    root = config.state_root / "research-history"
    store = HistoryStore(root)
    downloaded = 0
    successful = 0
    failures: list[str] = []
    observations: dict[str, Any] = {
        "time_basis": settings.mt5.read_only.broker_time_zone,
        "time_reference": settings.mt5.read_only.broker_time_reference,
        "anchors": {
            tf.value: at.isoformat() for tf, at in settings.mt5.read_only.bar_anchors.items()
        },
        "costs": {},
        "specifications": {},
        "sessions": {},
    }
    with MT5ReadOnlyAdapter(settings.mt5) as adapter:
        identity = adapter.identity
        if (
            identity.account_ref != config.execution.account_ref
            or identity.server_ref != config.execution.server_ref
        ):
            raise PermissionError("expected research account differs")
        observations["account_currency"] = adapter.account().currency
        for symbol in Symbol:
            spec = adapter.specification(symbol)
            observations["specifications"][symbol.value] = spec.model_dump(mode="json")
            schedule = adapter._schedule(adapter.mapping(symbol))
            observations["sessions"][symbol.value] = (
                schedule.model_dump(mode="json") if schedule else None
            )
            if symbol in config.costs:
                from codex_trading.assurance.models import CurrentCosts

                observations["costs"][symbol.value] = CurrentCosts.model_validate_json(
                    load_json(config.costs[symbol])
                ).model_dump(mode="json")
            for timeframe in FRAMES:
                if downloaded >= budget:
                    continue
                before = len(
                    store.manifests(
                        identity.account_ref,
                        symbol,
                        timeframe,
                        window=(start, end),
                        verify=False,
                        all_generations=True,
                    )
                )
                try:
                    result = HistorySynchronizer(adapter, store).sync(
                        symbol,
                        timeframe,
                        start,
                        end,
                        retry_incomplete=False,
                        chunk_bars=1000,
                        max_chunks=budget - downloaded,
                    )
                    downloaded += result.downloaded_chunks
                    successful += result.downloaded_chunks
                except MT5Error as error:
                    if error.kind not in {
                        ErrorKind.DATA_QUALITY,
                        ErrorKind.NO_HISTORY,
                        ErrorKind.REQUEST,
                    }:
                        raise
                    after = len(
                        store.manifests(
                            identity.account_ref,
                            symbol,
                            timeframe,
                            window=(start, end),
                            verify=False,
                            all_generations=True,
                        )
                    )
                    # Preserve partial acquisitions, charge the failed attempt to
                    # the budget, and share other instruments without inventing coverage.
                    downloaded += max(0, after - before) + 1
                    successful += max(0, after - before)
                    failures.append(
                        symbol.value + ":" + timeframe.value + ":" + error.kind.value.upper()
                    )
        output_dir = config.state_root / "research-exports"
        output = output_dir / (datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + ".zip")
        snapshots = export_fundamentals(config, start, end)
        export_archive(
            store,
            identity.account_ref,
            identity.server_ref,
            start,
            end,
            datetime.now(UTC),
            output,
            observations=observations,
            fundamentals=[s.model_dump(mode="json") for s in snapshots],
            issues=failures,
        )
    manifest = inspect_archive(output)
    return {
        "archive": str(output),
        "sha256": file_digest(output),
        "downloaded_chunks": successful,
        "request_budget_used": downloaded,
        "incomplete_inputs": list(manifest.incomplete_inputs),
        "trading_enabled": False,
        "resume": "Rerun the same collection command; committed intervals are reused.",
    }


def export_fundamentals(
    config: WorkerConfig,
    start: datetime,
    end: datetime,
) -> tuple[FundamentalSnapshot, ...]:
    """Project actual recorded receipts at closed-M15 cutoffs; never backdate news."""
    from codex_trading.calendar.fundamental import StoredCalendarSource, merge_bundles
    from codex_trading.calendar.models import CalendarConfig
    from codex_trading.news import NewsCollector, NewsConfig

    pointer = Path("config/paper-setup.windows.json")
    if not pointer.exists():
        return ()
    report = json.loads(pointer.read_text(encoding="utf-8"))
    news = NewsConfig.model_validate_json(load_json(Path(report["news_config"])))
    if not news.database.is_file():
        return ()
    with closing(sqlite3.connect(news.database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute(
            "SELECT min(at) FROM news_fetches WHERE at<=?", (end.isoformat(),)
        ).fetchone()
    if not row or not row[0]:
        return ()
    # bundle() is a pure read of existing journal records; avoid constructor/schema writes.
    source = object.__new__(NewsCollector)
    source.config = news
    calendar = (
        StoredCalendarSource(CalendarConfig.model_validate_json(load_json(config.calendar_config)))
        if config.calendar_config
        else None
    )
    first = max(start, datetime.fromisoformat(row[0]))
    boundary = int(first.timestamp()) // 900 * 900 + 900
    stamps = range(boundary, int(end.timestamp()) + 1, 900)
    # Bounded export of the latest 5000 M15 observations; earlier absence remains explicit.
    result = []
    for value in stamps[max(0, len(stamps) - 5000) :]:
        cutoff = datetime.fromtimestamp(value, UTC)
        public = source.bundle(cutoff)
        calendars = tuple(calendar.collect(symbol, cutoff) for symbol in Symbol) if calendar else ()
        bundle = merge_bundles(public, *calendars) if calendars else public
        # Calendar projection per instrument shares event IDs; deduplicate exact facts/feeds.
        bundle = FundamentalBundle(
            facts=tuple({f.model_dump_json(): f for f in bundle.facts}.values()),
            feeds=tuple({f.model_dump_json(): f for f in bundle.feeds}.values()),
        )
        result.append(FundamentalSnapshot(as_of=cutoff, bundle=bundle))
    return tuple(result)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only historical collection and offline research intake"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    collect = sub.add_parser("collect")
    collect.add_argument("--env-file", type=Path, default=Path(".env.windows"))
    collect.add_argument("--days", type=int, default=730)
    collect.add_argument("--max-chunks", type=int, default=300)
    collect.add_argument("--allow-mt5", action="store_true", required=True)
    check = sub.add_parser("inspect")
    check.add_argument("archive", type=Path)
    intake = sub.add_parser("import")
    intake.add_argument("archive", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "collect":
            if not 30 <= args.days <= 1825 or not 1 <= args.max_chunks <= 2000:
                raise ValueError("collection bounds exceeded")
            with prepared_environment() as report:
                settings = Settings(_env_file=args.env_file)
                config = WorkerConfig.model_validate_json(load_json(Path(report["worker_config"])))
                with ProcessLock("research-export-" + (config.execution.account_ref or "unbound")):
                    result = collect_history(config, settings, args.days, args.max_chunks)
            print(json.dumps(result))
        elif args.command == "inspect":
            print(inspect_archive(args.archive).model_dump_json())
        else:
            root = Settings(_env_file=None).research_root
            print(
                json.dumps(
                    {"dataset": str(import_archive(args.archive, root)), "trading_enabled": False}
                )
            )
        return 0
    except Exception:
        print('{"error":"RESEARCH_DATA_OPERATION_FAILED","trading_enabled":false}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
