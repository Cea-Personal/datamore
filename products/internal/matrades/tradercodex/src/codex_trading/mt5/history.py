"""Immutable Parquet chunks with transactional, resumable coverage checkpoints."""

import hashlib
import logging
import os
import sqlite3
import tempfile
from collections.abc import Callable
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Self
from uuid import uuid4

import pandas as pd
from pydantic import Field, model_validator

from codex_trading.logging import LogEvent
from codex_trading.models import Digest, Model, Symbol, Text, UtcTime, as_utc
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.schemas import (
    Candle,
    CandleBatch,
    Completeness,
    SymbolMapping,
    Timeframe,
    require_interval,
)


def storage_boundary[**P, T](function: Callable[P, T]) -> Callable[P, T]:
    @wraps(function)
    def guarded(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return function(*args, **kwargs)
        except MT5Error:
            raise
        except (OSError, sqlite3.Error, ValueError, TypeError):
            raise MT5Error(ErrorKind.STORAGE) from None

    return guarded


class HistoryManifest(Model):
    schema_version: int = Field(default=1, ge=1, le=1)
    broker: Text
    account_ref: Digest
    server_ref: Digest
    mapping: SymbolMapping
    timeframe: Timeframe
    interval_start: UtcTime
    interval_end: UtcTime
    first_candle: UtcTime | None
    last_candle: UtcTime | None
    collected_at: UtcTime
    completeness: Completeness
    missing_opens: tuple[UtcTime, ...]
    excluded_incomplete: int = Field(ge=0)
    issues: tuple[str, ...]
    rows: int = Field(ge=0)
    parquet_file: str = Field(pattern=r"^[a-f0-9]{32}\.parquet$")
    parquet_sha256: Digest
    received_rows_sha256: Digest
    policy_sha256: Digest

    @model_validator(mode="after")
    def consistent_interval(self) -> Self:
        require_interval(self.interval_start, self.interval_end)
        if self.interval_end > self.collected_at:
            raise ValueError("future interval cannot be checkpointed")
        if self.rows == 0 and (self.first_candle or self.last_candle):
            raise ValueError("empty chunk cannot have candle bounds")
        if self.rows > 0 and (self.first_candle is None or self.last_candle is None):
            raise ValueError("nonempty chunk needs candle bounds")
        return self


class SyncResult(Model):
    downloaded_chunks: int
    written_rows: int
    manifests: tuple[HistoryManifest, ...]


class HistoryStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _series(self, account_ref: Digest, symbol: Symbol, timeframe: Timeframe) -> Path:
        # Validate identity even when called by a non-adapter client.
        if len(account_ref) != 64 or any(char not in "0123456789abcdef" for char in account_ref):
            raise MT5Error(ErrorKind.STORAGE)
        path = self.root / account_ref / symbol.value / timeframe.value
        if not path.resolve().is_relative_to(self.root.resolve()):
            raise MT5Error(ErrorKind.STORAGE)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def _catalog(directory: Path) -> sqlite3.Connection:
        connection = sqlite3.connect(directory / "catalog.sqlite3", timeout=5)
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1, 2):
                raise MT5Error(ErrorKind.STORAGE)
            if version == 1:
                connection.execute("ALTER TABLE chunks RENAME TO legacy_chunks")
            connection.execute("""CREATE TABLE IF NOT EXISTS chunks (
                interval_start TEXT NOT NULL, interval_end TEXT NOT NULL,
                collected_at TEXT NOT NULL, policy TEXT NOT NULL,
                generation TEXT PRIMARY KEY, payload TEXT NOT NULL
            )""")
            if version == 1:
                for (payload,) in connection.execute(
                    "SELECT payload FROM legacy_chunks"
                ).fetchall():
                    item = HistoryManifest.model_validate_json(payload)
                    connection.execute(
                        "INSERT INTO chunks VALUES(?,?,?,?,?,?)",
                        (
                            item.interval_start.isoformat(),
                            item.interval_end.isoformat(),
                            item.collected_at.isoformat(),
                            item.policy_sha256,
                            item.parquet_file,
                            payload,
                        ),
                    )
                connection.execute("DROP TABLE legacy_chunks")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS chunks_window "
                "ON chunks(interval_end,interval_start,collected_at)"
            )
            connection.execute("PRAGMA user_version=2")
            connection.commit()
        except BaseException:
            connection.rollback()
            connection.close()
            raise
        return connection

    @storage_boundary
    def save(self, batch: CandleBatch, policy_sha256: Digest) -> HistoryManifest:
        # Revalidate even an unchecked model_copy before creating durable coverage.
        batch = CandleBatch.model_validate(batch.model_dump())
        directory = self._series(batch.identity.account_ref, batch.mapping.symbol, batch.timeframe)
        filename = f"{uuid4().hex}.parquet"
        final = directory / filename
        temporary: Path | None = None
        committed = False
        try:
            rows = [candle.model_dump(mode="json") for candle in batch.candles]
            frame = pd.DataFrame(rows, columns=list(Candle.model_fields))
            frame["time"] = pd.to_datetime(frame["time"], utc=True)
            frame["real_volume"] = pd.array(frame["real_volume"].tolist(), dtype="Int64")
            # All prices are decimal strings in Parquet: no precision lost through float conversion.
            with tempfile.NamedTemporaryFile(
                dir=directory, suffix=".partial", delete=False
            ) as stream:
                temporary = Path(stream.name)
            frame.to_parquet(temporary, engine="pyarrow", index=False)
            with temporary.open("rb+") as stream:
                os.fsync(stream.fileno())
            digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
            os.replace(temporary, final)
            manifest = HistoryManifest(
                broker=batch.identity.broker,
                account_ref=batch.identity.account_ref,
                server_ref=batch.identity.server_ref,
                mapping=batch.mapping,
                timeframe=batch.timeframe,
                interval_start=batch.requested_start,
                interval_end=batch.requested_end,
                first_candle=batch.candles[0].time if batch.candles else None,
                last_candle=batch.candles[-1].time if batch.candles else None,
                collected_at=batch.collected_at,
                completeness=batch.completeness,
                missing_opens=batch.missing_opens,
                excluded_incomplete=batch.excluded_incomplete,
                issues=batch.issues,
                rows=len(batch.candles),
                parquet_file=filename,
                parquet_sha256=digest,
                received_rows_sha256=batch.raw_sha256,
                policy_sha256=policy_sha256,
            )
            connection = self._catalog(directory)
            try:
                with connection:
                    connection.execute(
                        "INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            manifest.interval_start.isoformat(),
                            manifest.interval_end.isoformat(),
                            manifest.collected_at.isoformat(),
                            manifest.policy_sha256,
                            manifest.parquet_file,
                            manifest.model_dump_json(),
                        ),
                    )
                committed = True
            finally:
                connection.close()
            # Catalog commit is the checkpoint. Crash orphans never count as coverage.
            logging.getLogger("codex_trading").info(
                LogEvent.MT5_HISTORY_STORED, extra={"symbol": batch.mapping.symbol}
            )
            return manifest
        except Exception:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            if not committed:
                final.unlink(missing_ok=True)
            raise

    @storage_boundary
    def read(self, manifest: HistoryManifest) -> tuple[Candle, ...]:
        directory = self._series(manifest.account_ref, manifest.mapping.symbol, manifest.timeframe)
        path = directory / manifest.parquet_file
        if path.resolve().parent != directory.resolve():
            raise MT5Error(ErrorKind.STORAGE)
        if hashlib.sha256(path.read_bytes()).hexdigest() != manifest.parquet_sha256:
            raise MT5Error(ErrorKind.STORAGE)
        frame = pd.read_parquet(path, engine="pyarrow")
        rows = [
            {str(key): None if pd.isna(value) else value for key, value in row.items()}
            for row in frame.to_dict("records")
        ]
        candles = tuple(Candle.model_validate(row) for row in rows)
        if len(candles) != manifest.rows or len({item.time for item in candles}) != len(candles):
            raise MT5Error(ErrorKind.STORAGE)
        if candles and (
            candles[0].time != manifest.first_candle
            or candles[-1].time != manifest.last_candle
            or list(candles) != sorted(candles, key=lambda item: item.time)
            or any(
                not manifest.interval_start <= item.time < manifest.interval_end for item in candles
            )
        ):
            raise MT5Error(ErrorKind.STORAGE)
        return candles

    @storage_boundary
    def manifests(
        self,
        account_ref: Digest,
        symbol: Symbol,
        timeframe: Timeframe,
        *,
        window: tuple[datetime, datetime] | None = None,
        as_of: datetime | None = None,
        policy: str | None = None,
        verify: bool = True,
        all_generations: bool = False,
    ) -> tuple[HistoryManifest, ...]:
        directory = self._series(account_ref, symbol, timeframe)
        connection = self._catalog(directory)
        try:
            clauses, params = [], []
            if window:
                require_interval(*window)
                clauses += ["interval_start < ?", "interval_end > ?"]
                params += [as_utc(window[1]).isoformat(), as_utc(window[0]).isoformat()]
            if as_of:
                clauses.append("collected_at <= ?")
                params.append(as_utc(as_of).isoformat())
            if policy:
                clauses.append("policy = ?")
                params.append(policy)
            where = " WHERE " + " AND ".join(clauses) if clauses else ""
            rows = connection.execute(
                "SELECT payload FROM chunks" + where + " ORDER BY collected_at,rowid", params
            ).fetchall()
        finally:
            connection.close()
        result = tuple(HistoryManifest.model_validate_json(row[0]) for row in rows)
        if not all_generations:
            latest = {(m.interval_start, m.interval_end): m for m in result}
            result = tuple(sorted(latest.values(), key=lambda m: m.interval_start))
        for manifest in result:
            if (
                manifest.account_ref != account_ref
                or manifest.mapping.symbol != symbol
                or manifest.timeframe != timeframe
            ):
                raise MT5Error(ErrorKind.STORAGE)
            if verify:
                self.read(manifest)
        return result


def uncovered_intervals(
    start: datetime,
    end: datetime,
    coverage: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    cursor = start
    gaps: list[tuple[datetime, datetime]] = []
    for left, right in sorted(coverage):
        if right <= cursor or left >= end:
            continue
        if left > cursor:
            gaps.append((cursor, min(left, end)))
        cursor = max(cursor, min(right, end))
    if cursor < end:
        gaps.append((cursor, end))
    return gaps


class HistorySynchronizer:
    """Single-writer synchronizer. File data is historical and is never a current quote cache."""

    def __init__(self, adapter: MT5ReadOnlyAdapter, store: HistoryStore) -> None:
        self.adapter = adapter
        self.store = store

    def sync(
        self,
        symbol: Symbol,
        timeframe: Timeframe,
        start: datetime,
        end: datetime,
        *,
        chunk_bars: int = 1000,
        retry_incomplete: bool = True,
        max_chunks: int | None = None,
    ) -> SyncResult:
        start, end = as_utc(start), as_utc(end)
        require_interval(start, end)
        if type(chunk_bars) is not int or not 0 < chunk_bars <= self.adapter.max_bars_per_request:
            raise MT5Error(ErrorKind.CONFIGURATION)
        if max_chunks is not None and (type(max_chunks) is not int or max_chunks < 1):
            raise MT5Error(ErrorKind.CONFIGURATION)
        mapping = self.adapter.mapping(symbol)
        identity = self.adapter.identity
        policy = self.adapter.history_policy_digest()
        existing = self.store.manifests(
            identity.account_ref, symbol, timeframe, window=(start, end), policy=policy
        )
        if any(
            item.mapping != mapping or item.server_ref != identity.server_ref for item in existing
        ):
            raise MT5Error(ErrorKind.SYMBOL_MAPPING)
        coverage = [
            (item.interval_start, item.interval_end)
            for item in existing
            if item.policy_sha256 == policy
            and item.excluded_incomplete == 0
            and (item.completeness != Completeness.INCOMPLETE or not retry_incomplete)
        ]
        downloaded = written = 0
        for left, right in uncovered_intervals(start, end, coverage):
            cursor = left
            while cursor < right:
                if max_chunks is not None and downloaded >= max_chunks:
                    break
                stop = min(
                    right,
                    self.adapter.broker_time_basis.advance(
                        cursor, timeframe.duration * chunk_bars, grid=timeframe.duration
                    ),
                )
                batch = self.adapter.history(symbol, timeframe, cursor, stop)
                self.store.save(batch, policy)
                downloaded += 1
                written += len(batch.candles)
                cursor = stop
        return SyncResult(
            downloaded_chunks=downloaded,
            written_rows=written,
            manifests=self.store.manifests(
                identity.account_ref,
                symbol,
                timeframe,
                window=(start, end),
                policy=policy,
                verify=False,
            ),
        )
