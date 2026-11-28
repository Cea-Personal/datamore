"""All portfolio accounts, money and approvals are synthetic unit fixtures."""

from decimal import Decimal

import pytest

from codex_trading.portfolio.engine import PortfolioRiskEngine
from codex_trading.portfolio.models import BrokerBook, PortfolioPolicy
from codex_trading.portfolio.store import RiskStore
from tests.assurance.conftest import assurance_case as assurance_case
from tests.assurance.conftest import context_for as context_for
from tests.assurance.conftest import costs as costs
from tests.assurance.conftest import spec_for as spec_for


class Calculator:
    def calculate_profit(self, side, broker_symbol, volume, entry, exit):
        return (exit - entry) * volume * Decimal(100) * (1 if side == 0 else -1)

    def calculate_margin(self, side, broker_symbol, volume, entry):
        return volume * entry


@pytest.fixture
def risk_case(assurance_case, tmp_path):
    case = assurance_case
    now = case["now"]
    report = case["engine"]().evaluate(case["request"], now=now)
    assert report.decision == "APPROVE_FOR_RISK_REVIEW"
    execution = case["request"].execution
    account = execution.account
    book = BrokerBook(
        account=account,
        health=execution.health,
        positions=(),
        orders=(),
        deals=(),
        history_start=now.replace(hour=0),
        observed_at=now,
        complete=True,
    )
    policy = PortfolioPolicy(
        account_ref=account.identity.account_ref,
        server_ref=account.identity.server_ref,
        kill_switch=False,
        cost_per_lot={s: Decimal(2) for s in case["spec"].symbols},
    )
    store = RiskStore(tmp_path / "portfolio.sqlite3")

    def engine(settings=policy):
        return PortfolioRiskEngine(settings, store, case["journal"], Calculator())

    return {
        **case,
        "report": report,
        "book": book,
        "risk_policy": policy,
        "store": store,
        "risk_engine": engine,
        "specification": execution.specification,
    }
