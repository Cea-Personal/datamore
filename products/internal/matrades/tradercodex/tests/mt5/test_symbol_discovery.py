"""Product identity must not be inferred from denomination/P&L currencies alone."""

import json
from datetime import timedelta
from decimal import Decimal

import pytest

from codex_trading.cli import main
from codex_trading.config import Settings
from codex_trading.models import Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.policy import ReadOnlyPolicy

from .fake import instrument


@pytest.fixture
def observed_spot_gold():
    # Public product fields supplied by the operator's real symbols_get diagnostic.
    # Other fields from instrument() are synthetic inputs for specification tests.
    return dict(
        instrument("XAUUSD", "USD"),
        description="Gold (Spot)",
        path="Metals\\XAUUSD",
        currency_margin="USD",
        trade_calc_mode=4,
        trade_contract_size=100.0,
        trade_tick_size=0.01,
        volume_min=0.01,
        volume_max=500.0,
        volume_step=0.01,
    )


def test_observed_usd_denominated_spot_gold_maps_without_rewriting_broker_currencies(
    adapter, fake, observed_spot_gold
):
    fake.symbols = [observed_spot_gold]
    mapping = adapter.mapping(Symbol.XAUUSD)
    assert mapping.broker_symbol == "XAUUSD"
    assert mapping.base_currency == "USD" and mapping.profit_currency == "USD"
    spec = adapter.specification(Symbol.XAUUSD)
    assert spec.contract_size == Decimal("100")
    assert spec.tick_size == Decimal("0.01")
    assert (spec.volume_min, spec.volume_max, spec.volume_step) == (
        Decimal("0.01"),
        Decimal("500"),
        Decimal("0.01"),
    )
    assert all(op not in {"symbol_select", "login", "order_send"} for op, _, _ in fake.calls)


def test_observed_spot_gold_catalog_is_compatible_without_selection(
    adapter, fake, observed_spot_gold
):
    fake.symbols = [dict(observed_spot_gold, select=False)]
    (row,) = adapter.symbol_catalog("XAUUSD")
    assert row["compatible_instruments"] == ["XAUUSD"]
    assert row["currency_base"] == "USD" and not row["select"]
    assert all(op not in {"symbol_select", "login", "order_send"} for op, _, _ in fake.calls)


@pytest.mark.parametrize(
    "change",
    [
        {"currency_base": "EUR"},
        {"currency_profit": "EUR"},
        {"currency_margin": "EUR"},
        {"trade_calc_mode": 0},
        {"trade_calc_mode": 1},
        {"trade_calc_mode": 2},
        {"trade_calc_mode": 5},
        {"trade_calc_mode": 32},
        {"trade_calc_mode": None},
        {"trade_calc_mode": False},
        {"custom": True},
        {"custom": None},
        {"name": "GOLD"},
        {"name": "XAUUSD.demo"},
        {"name": "ADS.XE"},
        {"description": "Gold mining shares"},
        {"description": "Gold (Futures)"},
        {"description": "Gold"},
        {"path": "Stocks\\XAUUSD"},
        {"path": "Metals\\XAUUSD_FUTURE"},
    ],
)
def test_usd_denominated_gold_exception_requires_observed_product_evidence(
    observed_spot_gold, change
):
    assert not MT5ReadOnlyAdapter._compatible(Symbol.XAUUSD, dict(observed_spot_gold, **change))


@pytest.mark.parametrize(
    "missing",
    [
        "name",
        "description",
        "path",
        "currency_base",
        "currency_profit",
        "currency_margin",
        "trade_calc_mode",
        "custom",
    ],
)
def test_usd_denominated_gold_missing_evidence_remains_blocked(observed_spot_gold, missing):
    observed_spot_gold.pop(missing)
    assert not MT5ReadOnlyAdapter._compatible(Symbol.XAUUSD, observed_spot_gold)


def test_spot_gold_does_not_match_other_instruments(observed_spot_gold):
    assert not MT5ReadOnlyAdapter._compatible(Symbol.EURUSD, observed_spot_gold)
    assert not MT5ReadOnlyAdapter._compatible(Symbol.BTCUSD, observed_spot_gold)


def test_usd_denominated_gold_does_not_bypass_ambiguous_mapping(adapter, fake, observed_spot_gold):
    fake.symbols.append(observed_spot_gold)
    with pytest.raises(MT5Error) as error:
        adapter.mapping(Symbol.XAUUSD)
    assert error.value.kind == ErrorKind.SYMBOL_MAPPING


def test_usd_gold_override_is_rechecked_against_current_symbol_info(
    fake, mt5_settings, now, observed_spot_gold
):
    fake.symbols.append(observed_spot_gold)
    settings = mt5_settings.model_copy(
        update={"read_only": ReadOnlyPolicy(symbol_overrides={Symbol.XAUUSD: "XAUUSD"})}
    )
    with MT5ReadOnlyAdapter(settings, fake, clock=lambda: now) as adapter:
        assert adapter.mapping(Symbol.XAUUSD).broker_symbol == "XAUUSD"

        def change_description(operation):
            if operation == "symbol_info":
                observed_spot_gold.update(description="Gold (Futures)")

        fake.hook = change_description
        with pytest.raises(MT5Error) as error:
            adapter.mapping(Symbol.XAUUSD)
        assert error.value.kind == ErrorKind.SYMBOL_MAPPING


def test_spot_gold_quotes_still_require_fresh_prices(adapter, fake, now, observed_spot_gold):
    fake.symbols = [observed_spot_gold]
    fake.tick.update(bid=2600.0, ask=2600.3)
    assert adapter.current_quote(Symbol.XAUUSD).tick.bid == Decimal("2600.0")
    stale = now - timedelta(seconds=10)
    fake.tick.update(time=int(stale.timestamp()), time_msc=int(stale.timestamp() * 1000))
    with pytest.raises(MT5Error) as error:
        adapter.current_quote(Symbol.XAUUSD)
    assert error.value.kind == ErrorKind.STALE_PRICE


@pytest.mark.parametrize("mode", [0, 1, 32])
def test_eur_shares_cannot_be_mapped_to_eurusd_even_with_matching_currencies(adapter, fake, mode):
    fake.symbols.append(dict(instrument("ADS.XE", "EUR"), trade_calc_mode=mode))
    assert [item.broker_symbol for item in adapter.discover_symbols()[Symbol.EURUSD]] == [
        "EURUSD.a"
    ]
    assert adapter.mapping(Symbol.EURUSD).broker_symbol == "EURUSD.a"


def test_explicit_share_override_cannot_bypass_product_identity(fake, mt5_settings, now):
    fake.symbols.append(dict(instrument("ADS.XE", "EUR"), trade_calc_mode=32))
    settings = mt5_settings.model_copy(
        update={"read_only": ReadOnlyPolicy(symbol_overrides={Symbol.EURUSD: "ADS.XE"})}
    )
    with (
        MT5ReadOnlyAdapter(settings, fake, clock=lambda: now) as adapter,
        pytest.raises(MT5Error) as error,
    ):
        adapter.mapping(Symbol.EURUSD)
    assert error.value.kind == ErrorKind.SYMBOL_MAPPING


@pytest.mark.parametrize("name", ["EURUSD", "EURUSD.a", "mEURUSD", "EUR/USD.pro"])
@pytest.mark.parametrize("mode", [0, 5])
def test_real_pair_prefixes_and_suffixes_still_supported(name, mode):
    assert MT5ReadOnlyAdapter._compatible(
        Symbol.EURUSD, dict(instrument(name, "EUR"), trade_calc_mode=mode)
    )


@pytest.mark.parametrize(
    "change",
    [
        {"trade_calc_mode": None},
        {"trade_calc_mode": False},
        {"trade_calc_mode": 32},
        {"trade_calc_mode": 2},
        {"custom": True},
        {"currency_profit": "EUR"},
    ],
)
def test_missing_or_wrong_contract_metadata_stays_unavailable(change):
    assert not MT5ReadOnlyAdapter._compatible(
        Symbol.EURUSD, dict(instrument("EURUSD", "EUR"), **change)
    )


@pytest.mark.parametrize("name", ["BTCUSDT", "BTCUSDC", "XBTUSDT"])
def test_crypto_stablecoin_pair_is_not_btcusd(name):
    assert not MT5ReadOnlyAdapter._compatible(Symbol.BTCUSD, instrument(name, "BTC"))


def test_catalog_exposes_unmapped_gold_metadata_without_promoting_or_selecting(adapter, fake):
    fake.symbols.append(
        dict(
            instrument("XAUUSD.demo", "USD"),
            description="Gold spot contract",
            path="Metals\\Spot",
            select=False,
        )
    )
    rows = adapter.symbol_catalog("gold,xau")
    row = next(item for item in rows if item["name"] == "XAUUSD.demo")
    assert row["currency_base"] == "USD" and row["compatible_instruments"] == []
    assert not row["select"]
    assert all(op not in {"symbol_select", "login", "order_send"} for op, _, _ in fake.calls)
    assert "SYNTHETIC_SERVER" not in json.dumps(rows)


@pytest.mark.parametrize("search", ["", ",", "x" * 65, ",".join(["gold"] * 9)])
def test_invalid_catalog_filter_fails_before_native_access(adapter, fake, search):
    before = len(fake.calls)
    with pytest.raises(MT5Error):
        adapter.symbol_catalog(search)
    assert len(fake.calls) == before


def test_catalog_cli_invalid_input_never_connects(monkeypatch):
    def forbidden(*args):
        pytest.fail("invalid diagnostic input must not initialize MT5")

    monkeypatch.setattr("codex_trading.mt5.diagnostics.MT5ReadOnlyAdapter", forbidden)
    assert main(["mt5-catalog"]) == 2


def test_catalog_output_is_bounded_and_marks_truncation(adapter, fake, monkeypatch, capsys):
    fake.symbols = [
        dict(instrument(f"GOLD_VARIANT_{i}", "USD"), description="gold") for i in range(205)
    ]
    monkeypatch.setattr("codex_trading.mt5.diagnostics.MT5ReadOnlyAdapter", lambda _: adapter)
    assert main(["mt5-catalog", "--search", "gold"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert len(result["matches"]) == 200 and result["total_matches"] == 205
    assert result["truncated"] and not result["executable"] and not result["trading_enabled"]


def test_exact_recommended_dotenv_symbol_override_loads_and_process_precedence_is_visible(
    tmp_path, monkeypatch
):
    path = tmp_path / ".env.windows"
    path.write_text(
        "CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES='{"
        + '"EURUSD":"EURUSD","XAUUSD":"XAUUSD"'
        + "}'\n"
    )
    expected = {Symbol.EURUSD: "EURUSD", Symbol.XAUUSD: "XAUUSD"}
    assert Settings(_env_file=path).mt5.read_only.symbol_overrides == expected
    key = "CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES"
    monkeypatch.setenv(key, '{"EURUSD":"SYNTHETIC_OLD"}')
    assert Settings(_env_file=path).mt5.read_only.symbol_overrides[Symbol.EURUSD] == "SYNTHETIC_OLD"
    monkeypatch.delenv(key)
    assert Settings(_env_file=path).mt5.read_only.symbol_overrides == expected
