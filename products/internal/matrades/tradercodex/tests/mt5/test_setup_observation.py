import json
from datetime import timedelta

import pytest

from codex_trading.models import Symbol
from codex_trading.mt5.schemas import Timeframe
from codex_trading.mt5.setup_observation import FRAMES, collect, main

from .fake import rates


@pytest.fixture
def history_rows(fake):
    def provide(operation):
        if operation == "copy_rates_range":
            args = fake.calls[-1][1]
            frame = next(frame for frame in FRAMES if frame.sdk_value == args[1])
            fake.rate_rows = rates(args[2], 4, frame.duration)

    fake.hook = provide
    return provide


def test_observations_do_not_approve_limits_fees_or_anchors(adapter, fake, now, history_rows):
    sleeps = []
    result = collect(adapter, 3, 1, clock=lambda: now, sleep=sleeps.append)
    assert sleeps == [1, 1]
    assert not result["trading_enabled"] and not result["production_configuration_changed"]
    assert "SYNTHETIC_SERVER" not in json.dumps(result)
    for item in result["instruments"].values():
        assert not item["cost_verification"]["verified"]
        assert "commission" in item["cost_verification"]["pending"]
        assert item["spread_summary"]["accepted_samples"] == 3
        assert item["spread_summary"]["distinct_tick_timestamps"] == 1
        assert item["spread_summary"]["recommended_limit"] is None
        assert all("identity" not in key for key in item["specification"])
        assert all(frame["closed_opens_utc"] for frame in item["frames"].values())
        assert item["catalog_terms"]["swap_long"] is None  # Missing is not a zero fee.
    assert all(
        row["candidate_utc"] and not row["broker_verified"]
        for row in result["anchor_candidates"].values()
    )
    assert all(op not in {"login", "order_send", "order_check"} for op, _, _ in fake.calls)


def test_instrument_grid_disagreement_does_not_produce_a_global_anchor(
    adapter, fake, now, history_rows
):
    def shifted(operation):
        history_rows(operation)
        if operation == "copy_rates_range":
            args = fake.calls[-1][1]
            if args[0] == "GOLD.a" and args[1] == Timeframe.H4.sdk_value:
                for row in fake.rate_rows:
                    row["time"] += 3600

    fake.hook = shifted
    result = collect(adapter, 1, 1, clock=lambda: now)
    assert result["anchor_candidates"]["H4"] == {
        "candidate_utc": None,
        "status": "MISSING_OR_DIFFERENT_GRIDS",
        "broker_verified": False,
    }
    assert result["anchor_candidates"]["D1"]["candidate_utc"]


def test_stale_prices_are_recorded_as_errors_not_spread_samples(adapter, fake, now, history_rows):
    stale = now - timedelta(seconds=10)
    fake.tick.update(time=int(stale.timestamp()), time_msc=int(stale.timestamp() * 1000))
    result = collect(adapter, 1, 1, clock=lambda: now)
    for item in result["instruments"].values():
        assert item["spread_summary"]["accepted_samples"] == 0
        assert item["spread_summary"]["p95_points"] is None
        assert item["spread_summary"]["recommended_limit"] is None
        assert {"operation": "quote", "kind": "stale_price"} in item["errors"]


def test_point_change_during_sampling_discards_the_quote(
    adapter, fake, now, history_rows, monkeypatch
):
    original_quote = adapter.current_quote

    def changing_point(symbol):
        quote = original_quote(symbol)
        if symbol == Symbol.EURUSD:
            fake.symbols[0]["point"] = 0.0001
        return quote

    monkeypatch.setattr(adapter, "current_quote", changing_point)
    result = collect(adapter, 1, 1, clock=lambda: now)
    eur = result["instruments"]["EURUSD"]
    assert eur["spread_summary"]["accepted_samples"] == 0
    assert {"operation": "quote", "kind": "contract_changed"} in eur["errors"]


@pytest.mark.parametrize("mode", [0, 1, 5, 7])
def test_raw_swap_values_do_not_become_verified_usd_costs(adapter, fake, now, history_rows, mode):
    fake.symbols[0].update(swap_mode=mode, swap_long=-120.5, swap_short=0, swap_rollover3days=3)
    result = collect(adapter, 1, 1, clock=lambda: now)
    eur = result["instruments"]["EURUSD"]
    assert eur["catalog_terms"]["swap_mode"] == mode
    assert eur["catalog_terms"]["swap_long"] == -120.5
    assert eur["catalog_terms"]["swap_short"] == 0
    assert eur["catalog_terms"]["swap_rollover3days"] == 3
    assert not eur["cost_verification"]["verified"]
    assert "commission" in eur["cost_verification"]["pending"]


def test_missing_instrument_history_prevents_shared_anchor(adapter, fake, now, history_rows):
    fake.symbols = [row for row in fake.symbols if row["currency_base"] != "BTC"]
    result = collect(adapter, 1, 1, clock=lambda: now)
    assert result["instruments"]["BTCUSD"]["errors"] == [
        {"operation": "specification", "kind": "symbol_mapping"}
    ]
    assert all(row["candidate_utc"] is None for row in result["anchor_candidates"].values())


@pytest.mark.parametrize(
    "arguments",
    [
        ["--samples", "0"],
        ["--samples", "721"],
        ["--interval-seconds", "nan"],
        ["--samples", "720", "--interval-seconds", "60"],
    ],
)
def test_invalid_collection_bounds_never_initialize_mt5(monkeypatch, arguments):
    def forbidden(*args):
        pytest.fail("invalid sampling must not connect")

    monkeypatch.setattr("codex_trading.mt5.setup_observation.MT5ReadOnlyAdapter", forbidden)
    assert main(["--env-file", "unused.env", *arguments]) == 2


def test_command_writes_separate_observations_without_touching_configuration(
    adapter, fake, history_rows, monkeypatch, tmp_path, capsys
):
    monkeypatch.chdir(tmp_path)
    config = tmp_path / ".env.windows"
    config.write_text("CODEX_TRADING_MODE=PAPER\n")
    original = config.read_bytes()
    monkeypatch.setattr("codex_trading.mt5.setup_observation.MT5ReadOnlyAdapter", lambda _: adapter)
    assert main(["--env-file", str(config)]) == 0
    output = json.loads(capsys.readouterr().out)
    report = json.loads((tmp_path / output["report"]).read_text())
    assert report["kind"] == "BROKER_SETUP_OBSERVATION"
    assert config.read_bytes() == original
    assert not (tmp_path / "config").exists()
    assert not output["trading_enabled"]
