import importlib
import platform
import sys
from datetime import timedelta
from types import ModuleType

import pytest

from codex_trading.config import Settings
from codex_trading.models import Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.backend import OfficialMT5Backend
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.history import HistoryStore
from codex_trading.mt5.schemas import BrokerQuote, Timeframe

from .fake import rates


def test_redacted_quote_is_sourced_and_round_trips(adapter):
    quote = adapter.current_quote(Symbol.EURUSD)
    parsed = BrokerQuote.model_validate_json(quote.model_dump_json())
    assert parsed.tick.identity.account_ref == adapter.identity.account_ref
    assert parsed.tick.identity.login is None


def test_actual_terminal_transport_and_broker_health_distinguished(adapter, fake):
    fake.connected = False
    health = adapter.health()
    assert health.terminal_connected
    assert not health.broker_connected and not health.identity_verified


def test_sdk_errors_never_expose_exception_text(adapter, fake, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("SYNTHETIC_SECRET")

    monkeypatch.setattr(fake, "call", broken)
    with pytest.raises(MT5Error) as failure:
        adapter.account()
    assert failure.value.kind == ErrorKind.REQUEST
    assert "SYNTHETIC_SECRET" not in str(failure.value)


def test_last_error_failure_is_classified(adapter, fake, monkeypatch):
    fake.failures["positions_get"].append(-2)

    def broken():
        raise RuntimeError("SYNTHETIC_SECRET")

    monkeypatch.setattr(fake, "error_code", broken)
    with pytest.raises(MT5Error) as failure:
        adapter.positions()
    assert failure.value.kind == ErrorKind.REQUEST


def test_invalid_identity_payload_classified_and_shutdown(fake, mt5_settings, now):
    del fake.account["company"]
    value = MT5ReadOnlyAdapter(mt5_settings, fake, clock=lambda: now)
    with pytest.raises(MT5Error) as failure:
        value.connect()
    assert failure.value.kind == ErrorKind.DATA_QUALITY
    assert fake.calls[-1][0] == "shutdown"


def test_sdk_platform_and_import_failure(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    with pytest.raises(MT5Error):
        OfficialMT5Backend()
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(platform, "machine", lambda: "AMD64")

    def unavailable(_):
        raise ImportError("synthetic missing SDK")

    monkeypatch.setattr(importlib, "import_module", unavailable)
    with pytest.raises(MT5Error) as failure:
        OfficialMT5Backend()
    assert failure.value.kind == ErrorKind.UNSUPPORTED


def test_native_read_and_last_error(monkeypatch):
    sdk = ModuleType("SYNTHETIC_MT5_MODULE")
    sdk.terminal_info = lambda: {"connected": True}
    sdk.last_error = lambda: (-10005, "SYNTHETIC_SECRET")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(importlib, "import_module", lambda _: sdk)
    backend = OfficialMT5Backend()
    assert backend.call("terminal_info") == {"connected": True}
    assert backend.error_code() == -10005


def test_unchecked_future_batch_never_creates_checkpoint(adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=1)
    fake.rate_rows = rates(start, 1)
    batch = adapter.history(Symbol.EURUSD, Timeframe.M1, start, now)
    unchecked = batch.model_copy(update={"requested_end": now + timedelta(days=1)})
    store = HistoryStore(tmp_path)
    with pytest.raises(MT5Error) as failure:
        store.save(unchecked, adapter.history_policy_digest())
    assert failure.value.kind == ErrorKind.STORAGE
    assert not list(tmp_path.rglob("*.parquet"))


def test_schedule_config_failure_is_sanitized(fake, mt5_settings, tmp_path):
    path = tmp_path / "bad-schedule.json"
    path.write_text("SYNTHETIC_SECRET")
    policy = mt5_settings.read_only.model_copy(update={"schedule_file": path})
    with pytest.raises(MT5Error) as failure:
        MT5ReadOnlyAdapter(mt5_settings.model_copy(update={"read_only": policy}), fake)
    assert failure.value.kind == ErrorKind.CONFIGURATION
    assert "SYNTHETIC_SECRET" not in str(failure.value)
    assert fake.calls == []


def test_documented_policy_environment_parses_and_native_import_is_lazy(monkeypatch):
    monkeypatch.setenv("CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES", '{"XAUUSD":"GOLD.a"}')
    monkeypatch.setenv("CODEX_TRADING_MT5__READ_ONLY__BAR_ANCHORS", '{"M1":"2026-01-05T00:00:00Z"}')
    settings = Settings(_env_file=".env.example")
    assert settings.mt5.read_only.symbol_overrides[Symbol.XAUUSD] == "GOLD.a"
    before = sys.modules.get("MetaTrader5")
    MT5ReadOnlyAdapter(settings.mt5)
    assert sys.modules.get("MetaTrader5") is before


def test_broker_cent_currency_preserved_for_read_only_account(adapter, fake):
    fake.account["currency"] = "USDc"
    assert adapter.account().currency == "USDc"


def test_bad_symbol_catalog_is_classified(adapter, fake):
    del fake.symbols[0]["name"]
    with pytest.raises(MT5Error) as failure:
        adapter.discover_symbols()
    assert failure.value.kind == ErrorKind.DATA_QUALITY


def test_malformed_record_collection_classified(adapter, fake):
    fake.position_rows = 123
    with pytest.raises(MT5Error) as failure:
        adapter.positions()
    assert failure.value.kind == ErrorKind.DATA_QUALITY
