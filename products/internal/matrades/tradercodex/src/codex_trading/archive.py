"""Immutable dataset directories: Parquet bytes plus a provenance/hash manifest."""

import hashlib
import re
import shutil
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from pydantic import Field

from codex_trading.models import Digest, Model, Provenance, Symbol, Text


def validate_bars(frame: pd.DataFrame) -> None:
    required = ["Open", "High", "Low", "Close", "Volume"]
    if list(frame.columns) != required or frame.empty:
        raise ValueError("nonempty Open/High/Low/Close/Volume data required, in that order")
    if not isinstance(frame.index, pd.DatetimeIndex) or str(frame.index.tz) != "UTC":
        raise ValueError("UTC DatetimeIndex required")
    if frame.index.hasnans or not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError("bar times must be present, unique and increasing")
    if not np.isfinite(frame.to_numpy(dtype=float)).all():
        raise ValueError("finite numeric OHLCV data required")
    if (frame[["Open", "High", "Low", "Close"]] <= 0).any().any():
        raise ValueError("prices must be positive")
    if (frame.Volume < 0).any():
        raise ValueError("volume must be nonnegative")
    if (frame.High < frame[["Open", "Close", "Low"]].max(axis=1)).any() or (
        frame.Low > frame[["Open", "Close", "High"]].min(axis=1)
    ).any():
        raise ValueError("invalid OHLC geometry")


class DatasetManifest(Model):
    dataset_id: Text
    symbol: Symbol
    timeframe: Text
    source: Provenance
    parquet_sha256: Digest
    rows: int = Field(gt=0, strict=True)
    index_frequency: str | None = None


class ParquetArchive:
    def __init__(self, root: Path) -> None:
        self._root = root

    def _directory(self, dataset_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", dataset_id):
            raise ValueError("invalid dataset identifier")
        path = self._root / dataset_id
        if path.resolve().parent != self._root.resolve():
            raise ValueError("dataset path escapes archive")
        return path

    def write(
        self,
        dataset_id: str,
        frame: pd.DataFrame,
        symbol: Symbol,
        timeframe: str,
        source: Provenance,
    ) -> DatasetManifest:
        validate_bars(frame)
        if source.dataset_id != dataset_id:
            raise ValueError("dataset identifier must match provenance")
        directory = self._directory(dataset_id)
        self._root.mkdir(parents=True, exist_ok=True)
        directory.mkdir()  # Exclusive reservation; never overwrite an existing dataset.
        try:
            parquet = directory / "bars.parquet"
            frame.to_parquet(parquet, engine="pyarrow", index=True)
            manifest = DatasetManifest(
                dataset_id=dataset_id,
                symbol=symbol,
                timeframe=timeframe,
                source=source,
                parquet_sha256=hashlib.sha256(parquet.read_bytes()).hexdigest(),
                rows=len(frame),
                index_frequency=frame.index.freqstr
                if isinstance(frame.index, pd.DatetimeIndex)
                else None,
            )
            # Manifest is the commit marker. Incomplete/crashed writes are not readable datasets.
            (directory / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
            return manifest
        except Exception:
            shutil.rmtree(directory)
            raise

    def read(self, dataset_id: str) -> tuple[pd.DataFrame, DatasetManifest]:
        directory = self._directory(dataset_id)
        manifest = DatasetManifest.model_validate_json(
            (directory / "manifest.json").read_text(encoding="utf-8"),
        )
        parquet = directory / "bars.parquet"
        if manifest.dataset_id != dataset_id or manifest.source.dataset_id != dataset_id:
            raise ValueError("dataset manifest identity mismatch")
        if hashlib.sha256(parquet.read_bytes()).hexdigest() != manifest.parquet_sha256:
            raise ValueError("dataset content hash mismatch")
        frame = pd.read_parquet(parquet, engine="pyarrow")
        if manifest.index_frequency is not None:
            # Parquet preserves times/timezone but not pandas frequency metadata.
            # Constructor verifies the stored cadence rather than inferring missing bars.
            frame.index = pd.DatetimeIndex(frame.index, freq=manifest.index_frequency)
        validate_bars(frame)
        if len(frame) != manifest.rows:
            raise ValueError("dataset row count mismatch")
        return frame, manifest

    def row_count(self, dataset_id: str) -> int:
        self.read(dataset_id)  # Verify provenance and content before querying with DuckDB.
        with duckdb.connect(":memory:") as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM read_parquet(?)",
                [str(self._directory(dataset_id) / "bars.parquet")],
            ).fetchone()
        if row is None:
            raise RuntimeError("archive query returned no row")
        return int(row[0])
