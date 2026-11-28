from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from codex_trading.config import (
    ProductionConfig,
    RiskSettings,
    Settings,
    configuration_digest,
    load_production_config,
)
from codex_trading.models import (
    Assessment,
    ExecutionMode,
    MarketContext,
    Quote,
    SignalCandidate,
    StrategyDefinition,
)


def test_modes_and_safe_default():
    assert Settings().mode == ExecutionMode.PAPER
    assert Settings(mode=ExecutionMode.DEMO).mode == ExecutionMode.DEMO
    with pytest.raises(ValidationError, match="LIVE is disabled"):
        Settings(mode=ExecutionMode.LIVE)


def test_live_environment_is_rejected(monkeypatch):
    monkeypatch.setenv("CODEX_TRADING_MODE", "LIVE")
    with pytest.raises(ValidationError):
        Settings()


def test_nested_env_and_secrets(monkeypatch):
    monkeypatch.setenv("CODEX_TRADING_RISK__MAX_TRADE_RISK", "0.001")
    monkeypatch.setenv("CODEX_TRADING_MT5__PASSWORD", "synthetic-password")
    monkeypatch.setenv("CODEX_TRADING_TELEGRAM__BOT_TOKEN", "synthetic-token")
    config = Settings()
    assert config.risk.max_trade_risk == Decimal("0.001")
    assert config.mt5.password.get_secret_value() == "synthetic-password"
    for rendered in (str(config), repr(config), config.model_dump_json()):
        assert "synthetic-password" not in rendered
        assert "synthetic-token" not in rendered


def test_example_dotenv_loads():
    settings = Settings(_env_file=".env.example")
    assert settings.mode == ExecutionMode.PAPER
    assert settings.mt5.password is None


@pytest.mark.parametrize("value", [True, 3.1, "3.1", "invalid"])
def test_integer_settings_reject_bool_and_fractional_values(value):
    with pytest.raises(ValidationError):
        RiskSettings(max_open_positions=value)


def test_age_limit_environment_accepts_integer_string(monkeypatch):
    monkeypatch.setenv("CODEX_TRADING_RISK__QUOTE_MAX_AGE_SECONDS", "7")
    assert Settings().risk.quote_max_age_seconds == 7


@pytest.mark.parametrize("value", ["0", "-0.01", "1.01", "NaN", "Infinity"])
def test_invalid_risk_fraction(value):
    with pytest.raises(ValidationError):
        RiskSettings(max_trade_risk=value)


def test_risk_limits_consistent():
    with pytest.raises(ValidationError):
        RiskSettings(max_trade_risk="0.02", max_total_risk="0.01")


def test_extra_config_keys_rejected():
    with pytest.raises(ValidationError):
        RiskSettings(max_trade_riks="0.01")


def test_research_cannot_be_production(tmp_path):
    research = tmp_path / "research"
    research.mkdir()
    manifest = research / "production.toml"
    manifest.write_text("schema_version=1\nstrategies=[]\n")
    with pytest.raises(ValidationError):
        Settings(research_root=research, production_config=manifest)


def test_symlink_cannot_route_production_to_research(tmp_path):
    research = tmp_path / "research"
    research.mkdir()
    target = research / "proposal.toml"
    target.write_text("strategies=[]\n")
    path = tmp_path / "production.toml"
    settings = Settings(research_root=research, production_config=path)
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("host does not permit symlinks")
    with pytest.raises(ValueError, match="research"):
        load_production_config(settings)


def test_real_production_manifest_is_empty():
    config = load_production_config(Settings())
    assert config.strategies == ()


def test_missing_production_manifest_fails_closed(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_production_config(Settings(production_config=tmp_path / "absent.toml"))


def test_duplicate_strategies_rejected(strategy):
    with pytest.raises(ValidationError):
        ProductionConfig(strategies=(strategy, strategy))


def test_approval_requires_documented_validation_and_operator(strategy):
    data = strategy.model_dump()
    data["operator_approval_reference"] = None
    with pytest.raises(ValidationError):
        StrategyDefinition.model_validate(data)


def test_configuration_hash_excludes_secrets_and_tracks_policy():
    config = ProductionConfig()
    plain = Settings()
    secret = Settings(mt5={"password": "synthetic-secret"})
    assert configuration_digest(plain, config) == configuration_digest(secret, config)
    changed = Settings(risk={"max_trade_risk": "0.001"})
    assert configuration_digest(plain, config) != configuration_digest(changed, config)


def test_naive_time_rejected_and_offset_normalized(source):
    with pytest.raises(ValidationError):
        type(source).model_validate({**source.model_dump(), "observed_at": datetime(2026, 1, 5)})
    offset = timezone(timedelta(hours=2))
    data = source.model_dump()
    data.update(observed_at=source.observed_at.astimezone(offset))
    assert type(source).model_validate(data).observed_at.tzinfo == UTC


@pytest.mark.parametrize("price", ["0", "-1", "NaN", "Infinity"])
def test_invalid_quote_prices(price, source):
    with pytest.raises(ValidationError):
        Quote(symbol="EURUSD", bid=price, ask="2", source=source)


def test_inverted_quote_rejected(source):
    with pytest.raises(ValidationError):
        Quote(symbol="EURUSD", bid="2", ask="1", source=source)


@pytest.mark.parametrize(
    "change",
    [
        {"stop": "1.11"},
        {"target": "1.08"},
        {"symbol": "GBPUSD"},
        {"evidence": ()},
    ],
)
def test_invalid_signals_rejected(signal, change):
    with pytest.raises(ValidationError):
        SignalCandidate.model_validate({**signal.model_dump(), **change})


def test_sell_geometry_and_expiration(signal):
    data = {**signal.model_dump(), "side": "SELL", "stop": "1.12", "target": "1.09"}
    assert SignalCandidate.model_validate(data).side.value == "SELL"
    with pytest.raises(ValidationError):
        SignalCandidate.model_validate({**data, "expires_at": signal.created_at})


def test_immutable_domain_and_assessment_consistency(signal):
    with pytest.raises(ValidationError):
        signal.entry = Decimal("2")
    with pytest.raises(ValidationError):
        Assessment(allowed=False)
    with pytest.raises(ValidationError):
        Assessment(allowed=True, reasons=("kill_switch",))
    assert MarketContext().quote is None
