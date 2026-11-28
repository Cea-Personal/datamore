import hashlib
import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from codex_trading.assurance.models import AssurancePolicy, CurrentCosts
from codex_trading.calendar.models import CalendarConfig
from codex_trading.execution.worker import WorkerConfig
from codex_trading.intelligence.models import FactCategory, IntelligencePolicy
from codex_trading.models import Symbol
from codex_trading.mt5.schemas import Availability
from codex_trading.mt5.sessions import ScheduleFile
from codex_trading.news import NewsConfig, NewsSource
from codex_trading.operations.lock import ProcessLock
from codex_trading.operations.paper_setup import prepare
from codex_trading.portfolio.models import PortfolioPolicy
from codex_trading.strategies.registry import draft_manifest

NOW = datetime(2026, 10, 20, 20, tzinfo=UTC)
EVIDENCE = Path(__file__).resolve().parents[1] / "fixtures/paper-evidence.json"


def make_project(root):
    """Never read operator-owned files to construct an offline unit-test project."""
    (root / "config").mkdir(parents=True)
    shutil.copyfile(EVIDENCE, root / "config/broker-octa-paper.json")
    configurations = {
        "worker.json": WorkerConfig(),
        "portfolio.json": PortfolioPolicy(),
        "assurance.json": AssurancePolicy(),
        "intelligence.json": IntelligencePolicy(),
        "strategies.json": draft_manifest(),
        "forex-factory.ready.json": CalendarConfig(
            enabled=True,
            calendar_timezone="America/New_York",
            verified_unfiltered_source=True,
            accept_declared_history_timezone=True,
            covered_currencies=("USD", "EUR", "ALL"),
            history_days=30,
        ),
        "news.json": NewsConfig(
            enabled=True,
            sources=(
                NewsSource(
                    source_id="fed", categories=(FactCategory.RATES,), symbols=tuple(Symbol)
                ),
            ),
        ),
    }
    for name, configuration in configurations.items():
        (root / "config" / name).write_text(configuration.model_dump_json(indent=2))
    (root / ".env.windows").write_text(
        "CODEX_TRADING_MODE=PAPER\nCODEX_TRADING_MT5__LOGIN=101\nCODEX_TRADING_MT5__SERVER=SYNTHETIC_SERVER\nCODEX_TRADING_MT5__PASSWORD=SYNTHETIC_SECRET_MUST_STAY_LOCAL\n"
    )


@pytest.fixture
def project(tmp_path, monkeypatch):
    make_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(project, **kwargs):
    return prepare(project, project / ".env.windows", now=kwargs.get("now", NOW))


def test_preparation_binds_all_contracts_without_touching_environment_or_base_policies(project):
    before = {
        path: path.read_bytes()
        for path in (project / ".env.windows", *project.glob("config/*.json"))
    }
    result = run(project)
    worker = WorkerConfig.model_validate_json(Path(result["worker_config"]).read_text())
    risk = PortfolioPolicy.model_validate_json(worker.risk_policy.read_text())
    assurance = AssurancePolicy.model_validate_json(worker.assurance_policy.read_text())
    schedules = ScheduleFile.model_validate_json(
        Path(result["environment"]["CODEX_TRADING_MT5__READ_ONLY__SCHEDULE_FILE"]).read_text()
    )
    assert worker.execution.mode.value == "PAPER" and not worker.execution.demo_enabled
    assert worker.execution.account_ref == risk.account_ref == assurance.expected_account_ref
    assert worker.execution.server_ref == risk.server_ref == assurance.expected_server_ref
    assert risk.kill_switch and worker.emergency_disable.exists()
    assert not result["new_entries_enabled"] and result["strategy_authorizations"] == 0
    assert {str(k): v for k, v in assurance.max_spread_points.items()} == {
        "EURUSD": 14,
        "XAUUSD": 32,
        "BTCUSD": 3100,
    }
    contracts = {}
    for symbol, path in worker.costs.items():
        current = CurrentCosts.model_validate_json(path.read_text())
        assert current.account_ref == worker.execution.account_ref
        assert current.costs.commission_per_lot_per_side == 0
        assert current.costs.swap_long_per_lot_day == current.costs.swap_short_per_lot_day == 0
        assert current.costs.verified is False
        assert current.observed_at < NOW
        contracts[str(symbol)] = current.costs.contract_size
    assert contracts == {"EURUSD": 100000, "XAUUSD": 100, "BTCUSD": 1}
    assert len(schedules.schedules) == 3
    assert all(path.read_bytes() == content for path, content in before.items())
    for path in project.glob("config/paper-generated/**/*.json"):
        text = path.read_text()
        assert "SYNTHETIC_SECRET" not in text and "SYNTHETIC_SERVER" not in text


def test_unit_project_never_reads_operator_configuration(tmp_path, monkeypatch):
    import builtins
    import io

    operator_config = Path(__file__).resolve().parents[2] / "config"

    def guard(original):
        def open_file(path, *args, **kwargs):
            if isinstance(path, (str, Path)) and Path(path).resolve().is_relative_to(
                operator_config
            ):
                pytest.fail("offline unit fixture accessed operator configuration")
            return original(path, *args, **kwargs)

        return open_file

    monkeypatch.setattr(builtins, "open", guard(builtins.open))
    monkeypatch.setattr(io, "open", guard(io.open))
    make_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    result = run(tmp_path)
    assert not result["new_entries_enabled"]


@pytest.mark.parametrize("policy", ["worker", "portfolio", "assurance"])
@pytest.mark.parametrize("scope", ["account", "server"])
def test_initial_prebound_policy_cannot_be_rebound(project, policy, scope):
    path = project / "config" / (policy + ".json")
    data = json.loads(path.read_text())
    target = data["execution"] if policy == "worker" else data
    field = scope + "_ref"
    if policy == "assurance":
        field = "expected_" + field
    target[field] = "a" * 64
    path.write_text(json.dumps(data))
    before = path.read_bytes()
    with pytest.raises(ValueError, match="refuse to rebind an existing account configuration"):
        run(project)
    assert path.read_bytes() == before
    assert not (project / "config/paper-setup.windows.json").exists()


def test_seasonal_overrides_preserve_unknown_quote_and_bitcoin_hours(project):
    result = run(project)
    schedules = ScheduleFile.model_validate_json(
        Path(result["environment"]["CODEX_TRADING_MT5__READ_ONLY__SCHEDULE_FILE"]).read_text()
    ).schedules
    at = datetime(2026, 10, 26, 22, tzinfo=UTC)  # Tuesday 00:00 EET, after DST.
    from codex_trading.models import Symbol

    assert schedules[Symbol.XAUUSD].availability(at) == Availability.OPEN
    assert schedules[Symbol.EURUSD].availability(at) == Availability.OPEN
    assert schedules[Symbol.BTCUSD].availability(at) == Availability.UNKNOWN
    assert (
        schedules[Symbol.XAUUSD].quote_interval_availability(at, at + timedelta(minutes=1))
        == Availability.UNKNOWN
    )


def test_repreparation_does_not_renew_evidence_or_enable_entries(project):
    first = run(project)
    second = run(project, now=NOW + timedelta(hours=24))
    assert first["worker_config"] != second["worker_config"]
    assert not second["observed_costs_fresh"] and not second["cost_assumptions_verified"]
    assert Path(first["worker_config"]).exists()


def test_never_relaxes_existing_caps_or_risk_policy(project):
    path = project / "config/assurance.json"
    data = json.loads(path.read_text())
    data["max_spread_points"] = {"EURUSD": 10}
    path.write_text(json.dumps(data))
    risk_path = project / "config/portfolio.json"
    risk = json.loads(risk_path.read_text())
    risk["max_trade_risk"] = "0.001"
    risk_path.write_text(json.dumps(risk))
    result = run(project)
    worker = WorkerConfig.model_validate_json(Path(result["worker_config"]).read_text())
    assert json.loads(worker.assurance_policy.read_text())["max_spread_points"]["EURUSD"] == 10
    assert json.loads(worker.risk_policy.read_text())["max_trade_risk"] == "0.001"


def test_refuses_account_change_after_preparation(project):
    first = run(project)
    env = project / ".env.windows"
    env.write_text(env.read_text().replace("LOGIN=101", "LOGIN=202"))
    with pytest.raises(ValueError, match="switch"):
        run(project)
    assert json.loads((project / "config/paper-setup.windows.json").read_text()) == first


def test_no_configuration_changes_while_worker_is_running(project):
    account = hashlib.sha256(
        json.dumps(["SYNTHETIC_SERVER", "101"], separators=(",", ":")).encode()
    ).hexdigest()
    with ProcessLock("worker-" + account), pytest.raises(RuntimeError):
        run(project)
    assert not (project / "config/paper-setup.windows.json").exists()


def test_expired_session_evidence_rolls_back_without_publishing(project):
    with pytest.raises(ValueError, match="expired"):
        run(project, now=datetime(2026, 11, 3, tzinfo=UTC))
    assert not (project / "config/paper-setup.windows.json").exists()
    assert not list((project / "config/paper-generated").iterdir())
