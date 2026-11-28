import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from codex_trading.archive import ParquetArchive, validate_bars
from codex_trading.components.technical import indicators
from codex_trading.models import Symbol


@pytest.fixture
def bars():
    # Synthetic data tests file/indicator mechanics only; no market/performance claim.
    return pd.DataFrame(
        {
            "Open": [1.0, 2.0, 3.0],
            "High": [2.0, 3.0, 4.0],
            "Low": [0.5, 1.0, 2.0],
            "Close": [1.5, 2.5, 3.5],
            "Volume": [10.0, 20.0, 30.0],
        },
        index=pd.date_range("2026-01-05", periods=3, freq="h", tz="UTC"),
    )


def test_real_parquet_roundtrip_and_duckdb(tmp_path, bars, source):
    archive = ParquetArchive(tmp_path / "market")
    manifest = archive.write(source.dataset_id, bars, Symbol.EURUSD, "H1", source)
    stored, restored_manifest = archive.read(source.dataset_id)
    pd.testing.assert_frame_equal(stored, bars)
    assert restored_manifest == manifest
    assert archive.row_count(source.dataset_id) == 3
    with pytest.raises(FileExistsError):
        archive.write(source.dataset_id, bars, Symbol.EURUSD, "H1", source)


def test_content_tampering_detected(tmp_path, bars, source):
    archive = ParquetArchive(tmp_path)
    archive.write(source.dataset_id, bars, Symbol.EURUSD, "H1", source)
    path = tmp_path / source.dataset_id / "bars.parquet"
    path.write_bytes(path.read_bytes() + b"tampered")
    with pytest.raises(ValueError, match="content hash"):
        archive.read(source.dataset_id)


def test_manifest_identity_tampering_detected(tmp_path, bars, source):
    archive = ParquetArchive(tmp_path)
    archive.write(source.dataset_id, bars, Symbol.EURUSD, "H1", source)
    path = tmp_path / source.dataset_id / "manifest.json"
    data = json.loads(path.read_text())
    data["dataset_id"] = "wrong-identity"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="identity"):
        archive.read(source.dataset_id)


@pytest.mark.parametrize("dataset_id", ["../escape", "a/b", "/absolute", "", "x' OR 1=1"])
def test_invalid_dataset_paths_rejected(dataset_id, tmp_path):
    with pytest.raises(ValueError):
        ParquetArchive(tmp_path).read(dataset_id)


@pytest.mark.parametrize("problem", ["nan", "geometry", "volume", "duplicate", "naive", "empty"])
def test_invalid_bars_rejected(problem, bars):
    if problem == "nan":
        bars.iloc[0, 0] = np.nan
    elif problem == "geometry":
        bars.iloc[0, 1] = 0.8
    elif problem == "volume":
        bars.iloc[0, 4] = -1
    elif problem == "duplicate":
        bars.index = pd.DatetimeIndex([bars.index[0]] * len(bars))
    elif problem == "naive":
        bars.index = bars.index.tz_localize(None)
    else:
        bars = bars.iloc[:0]
    with pytest.raises(ValueError):
        validate_bars(bars)


def test_incomplete_dataset_is_not_readable(tmp_path):
    (tmp_path / "incomplete").mkdir()
    with pytest.raises(FileNotFoundError):
        ParquetArchive(tmp_path).read("incomplete")


def test_failed_write_cleans_reservation(tmp_path, bars, source, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("synthetic disk failure")

    monkeypatch.setattr(pd.DataFrame, "to_parquet", fail)
    with pytest.raises(OSError):
        ParquetArchive(tmp_path).write(source.dataset_id, bars, Symbol.EURUSD, "H1", source)
    assert not (tmp_path / source.dataset_id).exists()


def test_ta_indicators_preserve_warmup_and_do_not_look_ahead():
    close = pd.Series(np.arange(1.0, 31.0))
    result = indicators(close, window=14)
    assert result.sma.iloc[:13].isna().all()
    assert result.sma.iloc[13] == pytest.approx(7.5)
    assert result.rsi.iloc[-1] == pytest.approx(100)
    changed_future = close.copy()
    changed_future.iloc[-1] = 1000
    pd.testing.assert_frame_equal(result.iloc[:-1], indicators(changed_future).iloc[:-1])


@pytest.mark.parametrize("bad", [pd.Series([1.0, np.nan]), pd.Series([1.0, -1.0])])
def test_invalid_indicator_input(bad):
    with pytest.raises(ValueError):
        indicators(bad, window=2)


def test_invalid_indicator_window():
    with pytest.raises(ValueError):
        indicators(pd.Series([1.0, 2.0]), window=1)


def test_backtesting_library_offline_smoke():
    from backtesting import Backtest, Strategy

    class NoOrders(Strategy):
        def init(self):
            pass

        def next(self):
            pass

    frame = pd.DataFrame(
        {"Open": 10.0, "High": 11.0, "Low": 9.0, "Close": 10.0, "Volume": 1.0},
        index=pd.date_range("2026-01-05", periods=30, freq="h", tz="UTC"),
    )
    result = Backtest(frame, NoOrders, cash=10000, spread=0.001, commission=0.001).run()
    assert result["# Trades"] == 0
    assert result["Equity Final [$]"] == 10000
    assert len(hashlib.sha256(frame.to_json().encode()).hexdigest()) == 64
