"""Replay supplied public Bitcoin product metadata without native MT5 access."""

from datetime import timedelta
from decimal import Decimal

import pytest

from codex_trading.models import Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.policy import ReadOnlyPolicy

from .fake import instrument


@pytest.fixture
def observed_bitcoin():
    # Operator catalog: 2026-10-20T08:39:22.340668+00:00. Remaining fields
    # inherited from instrument() are synthetic inputs, not broker observations.
    return dict(
        instrument("BTCUSD", "USD"),
        description="Bitcoin",
        path="Crypto\\BTCUSD",
        currency_margin="USD",
        trade_calc_mode=4,
        trade_contract_size=1.0,
        trade_tick_size=0.01,
        volume_min=0.01,
        volume_max=500.0,
        volume_step=0.01,
    )


@pytest.fixture
def observed_crypto_catalog(observed_bitcoin):
    variants = [
        ("BCHUSD", "Bitcoin Cash", "Crypto\\BCHUSD", 10.0),
        (
            "BTCUSD.Daily",
            "Bitcoin Daily Expiration Crypto",
            "Crypto daily\\BTCUSD.Daily",
            1.0,
        ),
        (
            "BCHUSD.Daily",
            "Bitcoin Cash Daily Expiration Crypto",
            "Crypto daily\\BCHUSD.Daily",
            10.0,
        ),
    ]
    rows = [observed_bitcoin] + [
        dict(
            observed_bitcoin,
            name=name,
            description=description,
            path=path,
            trade_contract_size=contract_size,
            select=False,
        )
        for name, description, path, contract_size in variants
    ]
    funds = [
        ("BRRR.ETF", "Valkyrie Bitcoin Fund"),
        ("IBIT.ETF", "iShares Bitcoin Trust"),
        ("FBTC.ETF", "Fidelity Wise Origin Bitcoin Fund"),
        ("ARKB.ETF", "ARK 21SHARES BITCOIN ETF SHS BEN INT"),
        ("BITB.ETF", "Bitwise Bitcoin ETF"),
        ("BTCO.ETF", "INVESCO GALAXY BITCOIN ETF BTCO"),
        ("GBTC.ETF", "Grayscale Bitcoin Trust"),
    ]
    rows.extend(
        dict(
            observed_bitcoin,
            name=name,
            description=description,
            path=f"ETF\\{name}",
            trade_calc_mode=2,
            trade_contract_size=100.0,
            volume_max=100.0,
            select=False,
        )
        for name, description in funds
    )
    return rows


def test_observed_bitcoin_maps_with_its_own_contract_and_broker_currencies(
    adapter, fake, observed_bitcoin
):
    fake.symbols = [observed_bitcoin]
    spec = adapter.specification(Symbol.BTCUSD)
    assert spec.mapping.broker_symbol == "BTCUSD"
    assert spec.mapping.base_currency == "USD" and spec.mapping.profit_currency == "USD"
    assert spec.contract_size == Decimal("1")
    assert spec.tick_size == Decimal("0.01")
    assert (spec.volume_min, spec.volume_max, spec.volume_step) == (
        Decimal("0.01"),
        Decimal("500"),
        Decimal("0.01"),
    )
    assert all(op not in {"symbol_select", "login", "order_send"} for op, _, _ in fake.calls)


def test_supplied_catalog_maps_only_bitcoin_without_selecting_other_products(
    adapter, fake, observed_crypto_catalog
):
    fake.symbols = observed_crypto_catalog
    rows = adapter.symbol_catalog("BTC,XBT,BITCOIN")
    assert len(rows) == 11
    assert [row["name"] for row in rows if row["compatible_instruments"]] == ["BTCUSD"]
    assert rows[0]["compatible_instruments"] == ["BTCUSD"]
    assert adapter.mapping(Symbol.BTCUSD).broker_symbol == "BTCUSD"
    assert all(op not in {"symbol_select", "login", "order_send"} for op, _, _ in fake.calls)


@pytest.mark.parametrize(
    "change",
    [
        {"name": "BTCUSD.Daily"},
        {"name": "BCHUSD"},
        {"name": "BTCUSDT"},
        {"name": "BTCUSDC"},
        {"name": "BTCUSD.a"},
        {"name": "IBIT.ETF"},
        {"description": "Bitcoin Cash"},
        {"description": "Bitcoin Daily Expiration Crypto"},
        {"description": "Bitcoin Fund"},
        {"path": "Crypto daily\\BTCUSD"},
        {"path": "ETF\\BTCUSD"},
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
    ],
)
def test_usd_bitcoin_requires_the_observed_product_identity(observed_bitcoin, change):
    assert not MT5ReadOnlyAdapter._compatible(Symbol.BTCUSD, dict(observed_bitcoin, **change))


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
def test_missing_usd_bitcoin_identity_fields_are_not_guessed(observed_bitcoin, missing):
    observed_bitcoin.pop(missing)
    assert not MT5ReadOnlyAdapter._compatible(Symbol.BTCUSD, observed_bitcoin)


@pytest.mark.parametrize("base", ["USD", "BTC", "XBT"])
def test_daily_expiring_bitcoin_cannot_use_either_currency_mapping_path(observed_bitcoin, base):
    daily = dict(
        observed_bitcoin,
        name="BTCUSD.Daily",
        currency_base=base,
        description="Bitcoin Daily Expiration Crypto",
        path="Crypto daily\\BTCUSD.Daily",
    )
    assert not MT5ReadOnlyAdapter._compatible(Symbol.BTCUSD, daily)


@pytest.mark.parametrize("wrong", ["BCHUSD", "BTCUSD.Daily", "IBIT.ETF"])
def test_override_cannot_promote_other_bitcoin_related_products(
    fake, mt5_settings, now, observed_crypto_catalog, wrong
):
    fake.symbols = observed_crypto_catalog
    settings = mt5_settings.model_copy(
        update={"read_only": ReadOnlyPolicy(symbol_overrides={Symbol.BTCUSD: wrong})}
    )
    with (
        MT5ReadOnlyAdapter(settings, fake, clock=lambda: now) as adapter,
        pytest.raises(MT5Error) as error,
    ):
        adapter.mapping(Symbol.BTCUSD)
    assert error.value.kind == ErrorKind.SYMBOL_MAPPING


def test_bitcoin_ambiguity_stays_blocked(adapter, fake, observed_bitcoin):
    fake.symbols.append(observed_bitcoin)
    with pytest.raises(MT5Error) as error:
        adapter.mapping(Symbol.BTCUSD)
    assert error.value.kind == ErrorKind.SYMBOL_MAPPING


def test_bitcoin_metadata_is_rechecked_after_catalog_discovery(adapter, fake, observed_bitcoin):
    fake.symbols = [observed_bitcoin]

    def change_identity(operation):
        if operation == "symbol_info":
            observed_bitcoin["description"] = "Bitcoin Cash"

    fake.hook = change_identity
    with pytest.raises(MT5Error) as error:
        adapter.mapping(Symbol.BTCUSD)
    assert error.value.kind == ErrorKind.SYMBOL_MAPPING


def test_bitcoin_quote_is_fresh_and_stale_quotes_remain_rejected(
    adapter, fake, now, observed_bitcoin
):
    fake.symbols = [observed_bitcoin]
    fake.tick.update(bid=50000.0, ask=50010.0)  # Synthetic prices, not market observations.
    assert adapter.current_quote(Symbol.BTCUSD).tick.bid == Decimal("50000")
    stale = now - timedelta(seconds=10)
    fake.tick.update(time=int(stale.timestamp()), time_msc=int(stale.timestamp() * 1000))
    with pytest.raises(MT5Error) as error:
        adapter.current_quote(Symbol.BTCUSD)
    assert error.value.kind == ErrorKind.STALE_PRICE


def test_bitcoin_metadata_does_not_match_gold_or_eurusd(observed_bitcoin):
    assert not MT5ReadOnlyAdapter._compatible(Symbol.XAUUSD, observed_bitcoin)
    assert not MT5ReadOnlyAdapter._compatible(Symbol.EURUSD, observed_bitcoin)
