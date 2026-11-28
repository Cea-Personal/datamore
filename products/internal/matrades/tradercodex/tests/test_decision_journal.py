import sqlite3
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from codex_trading.components.assurance import TradeAssuranceEngine
from codex_trading.components.risk import PortfolioRiskEngine
from codex_trading.components.strategies import StrategyRegistry
from codex_trading.config import ProductionConfig, Settings, configuration_digest
from codex_trading.decision import DecisionService
from codex_trading.models import Assessment, DecisionStatus, ExecutionMode, Reason, TradeDecision
from codex_trading.persistence import SQLiteJournal


def service(journal, production, policy, mode=ExecutionMode.PAPER):
    settings = Settings(risk=policy, mode=mode)
    digest = configuration_digest(settings, production)
    journal.register_configuration(settings, production)
    return DecisionService(
        TradeAssuranceEngine(StrategyRegistry(production), policy),
        PortfolioRiskEngine(policy),
        journal,
        mode,
        digest,
    )


@pytest.fixture
def journal(tmp_path):
    with SQLiteJournal(tmp_path / "journal.sqlite3") as store:
        yield store


def test_paper_acceptance_persists_inputs_and_both_gates(
    journal,
    production,
    policy,
    signal,
    market,
    portfolio,
    estimate,
    now,
):
    decision = service(journal, production, policy).evaluate(
        signal,
        market,
        portfolio,
        estimate,
        now,
        kill_switch=False,
    )
    assert decision.status == DecisionStatus.PAPER_ACCEPTED
    assert decision.assurance.allowed and decision.portfolio_risk.allowed
    assert journal.find_signal(signal.signal_id) == decision
    assert decision.inputs.market.quote.source.provider == "SYNTHETIC_TEST_ONLY"
    assert journal.count() == 1


def test_default_kill_switch_and_empty_registry_are_safe(
    journal,
    policy,
    signal,
    market,
    portfolio,
    estimate,
    now,
):
    decision = service(journal, ProductionConfig(), policy).evaluate(
        signal,
        market,
        portfolio,
        estimate,
        now,
    )
    assert decision.status == DecisionStatus.NO_TRADE
    assert Reason.UNKNOWN_STRATEGY in decision.reasons
    assert Reason.KILL_SWITCH in decision.reasons
    assert journal.count() == 1


def test_demo_mode_cannot_accept_even_when_checks_pass(
    journal,
    production,
    policy,
    signal,
    market,
    portfolio,
    estimate,
    now,
):
    decision = service(journal, production, policy, ExecutionMode.DEMO).evaluate(
        signal,
        market,
        portfolio,
        estimate,
        now,
        kill_switch=False,
    )
    assert decision.status == DecisionStatus.NO_TRADE
    assert Reason.BROKER_EXECUTION_DISABLED in decision.reasons


def test_live_cannot_be_constructed(journal, production, policy):
    with pytest.raises(ValueError, match="LIVE"):
        DecisionService(Mock(), Mock(), journal, ExecutionMode.LIVE, "a" * 64)


def test_real_factory_remains_offline_and_default_denies(
    journal,
    signal,
    market,
    portfolio,
    estimate,
    now,
):
    from codex_trading.runtime import build_decision_service

    runtime = build_decision_service(Settings(), journal)
    result = runtime.evaluate(signal, market, portfolio, estimate, now)
    assert result.status == DecisionStatus.NO_TRADE
    assert Reason.UNKNOWN_STRATEGY in result.reasons
    assert journal.configuration(result.config_sha256) is not None


def test_coordinator_enforces_kill_switch_even_if_mock_gates_allow(
    journal,
    signal,
    market,
    portfolio,
    estimate,
    now,
):
    assurance, risk = Mock(), Mock()
    assurance.assess.return_value = Assessment(allowed=True)
    risk.assess.return_value = Assessment(allowed=True)
    digest = journal.register_configuration(Settings(), ProductionConfig())
    runtime = DecisionService(assurance, risk, journal, ExecutionMode.PAPER, digest)
    decision = runtime.evaluate(signal, market, portfolio, estimate, now)
    assert decision.status == DecisionStatus.NO_TRADE
    assert Reason.KILL_SWITCH in decision.reasons


@pytest.mark.parametrize("failed", ["assurance", "risk"])
def test_component_failures_deny_and_both_gates_are_called(
    failed,
    journal,
    signal,
    market,
    portfolio,
    estimate,
    now,
):
    assurance = Mock()
    risk = Mock()
    assurance.assess.return_value = Assessment(allowed=True)
    risk.assess.return_value = Assessment(allowed=True)
    target = assurance if failed == "assurance" else risk
    target.assess.side_effect = RuntimeError("synthetic-sensitive-exception")
    digest = journal.register_configuration(Settings(), ProductionConfig())
    runtime = DecisionService(assurance, risk, journal, ExecutionMode.PAPER, digest)
    decision = runtime.evaluate(signal, market, portfolio, estimate, now, kill_switch=False)
    assert decision.status == DecisionStatus.NO_TRADE
    assert Reason.COMPONENT_ERROR in decision.reasons
    assurance.assess.assert_called_once()
    risk.assess.assert_called_once()
    assert "synthetic-sensitive-exception" not in decision.model_dump_json()


def test_configuration_snapshot_is_replayable_and_secret_free(journal):
    import json

    settings = Settings(mt5={"password": "synthetic-never-journal-this"})
    digest = journal.register_configuration(settings, ProductionConfig())
    payload = journal.configuration(digest)
    assert "synthetic-never-journal-this" not in payload
    assert json.loads(payload)["settings"]["risk"]["max_trade_risk"] == "0.0025"


def test_retry_is_idempotent_and_changed_signal_identity_rejected(
    journal,
    production,
    policy,
    signal,
    market,
    portfolio,
    estimate,
    now,
):
    runtime = service(journal, production, policy)
    first = runtime.evaluate(signal, market, portfolio, estimate, now, kill_switch=False)
    assert runtime.evaluate(signal, market, portfolio, estimate, now, kill_switch=False) == first
    assert journal.count() == 1
    with pytest.raises(ValueError, match="identity reused"):
        runtime.evaluate(signal, market, portfolio, estimate, now, kill_switch=True)
    assert journal.count() == 1


def test_storage_failure_prevents_returning_success(
    production,
    policy,
    signal,
    market,
    portfolio,
    estimate,
    now,
):
    journal = Mock()
    journal.append.side_effect = sqlite3.OperationalError("disk full")
    with pytest.raises(sqlite3.OperationalError):
        service(journal, production, policy).evaluate(
            signal,
            market,
            portfolio,
            estimate,
            now,
            kill_switch=False,
        )


def test_missing_inputs_are_audited(journal, production, policy, now):
    from codex_trading.models import MarketContext

    result = service(journal, production, policy).evaluate(None, MarketContext(), None, None, now)
    assert result.status == DecisionStatus.NO_TRADE
    assert journal.count() == 1


def test_schema_reopens_and_audit_cannot_update_or_delete(
    tmp_path,
    journal,
    production,
    policy,
    signal,
    market,
    portfolio,
    estimate,
    now,
):
    decision = service(journal, production, policy).evaluate(
        signal,
        market,
        portfolio,
        estimate,
        now,
        kill_switch=False,
    )
    with sqlite3.connect(journal.path) as connection:
        for sql in ("DELETE FROM decisions", "UPDATE decisions SET status='NO_TRADE'"):
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                connection.execute(sql)
    journal.close()
    with SQLiteJournal(journal.path) as reopened:
        assert reopened.find_signal(signal.signal_id) == decision


def test_closed_and_future_schema_rejected(tmp_path):
    path = tmp_path / "future.sqlite3"
    store = SQLiteJournal(path)
    with pytest.raises(RuntimeError, match="explicitly opened"):
        store.count()
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA user_version=999")
    with pytest.raises(ValueError, match="schema"):
        store.open()


def test_unchecked_approval_cannot_enter_journal(
    journal,
    production,
    policy,
    signal,
    market,
    portfolio,
    estimate,
    now,
):
    denied = service(journal, production, policy).evaluate(signal, market, portfolio, estimate, now)
    forged = denied.model_copy(update={"status": DecisionStatus.PAPER_ACCEPTED})
    with pytest.raises(ValidationError):
        journal.append(forged)
    with pytest.raises(ValidationError):
        TradeDecision.model_validate_json(forged.model_dump_json())
