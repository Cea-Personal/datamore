import pytest

from codex_trading.execution.engine import ExecutionEngine
from codex_trading.execution.models import ExecutionPolicy
from codex_trading.execution.store import ExecutionStore
from codex_trading.strategies.registry import StrategyCatalog
from tests.portfolio.conftest import assurance_case as assurance_case
from tests.portfolio.conftest import context_for as context_for
from tests.portfolio.conftest import costs as costs
from tests.portfolio.conftest import risk_case as risk_case
from tests.portfolio.conftest import spec_for as spec_for


class DataAdapter:
    def __init__(self, case):
        self.case = case

    def account(self):
        return self.case["book"].account

    def specification(self, symbol):
        return self.case["specification"]

    def current_quote(self, symbol):
        return self.case["request"].execution.quote

    def calculate_profit(self, side, broker_symbol, volume, entry, exit):
        return (exit - entry) * volume * 100 * (1 if side == 0 else -1)


@pytest.fixture
def execution_case(risk_case, tmp_path):
    c = risk_case
    decision = c["risk_engine"]().evaluate(c["report"], c["book"], c["specification"], c["now"])
    assert decision.decision == "RESERVED"
    store = ExecutionStore(tmp_path / "execution.sqlite3")
    policy = ExecutionPolicy(
        account_ref=decision.account_ref, server_ref=c["book"].account.identity.server_ref
    )
    store.lease(decision.account_ref, "unit-worker", c["now"], 30)
    manifest = c["engine"]().catalog.manifest
    engine = ExecutionEngine(
        policy,
        store,
        c["store"],
        c["journal"],
        StrategyCatalog(manifest),
        DataAdapter(c),
        "unit-worker",
        lambda: c["now"],
        emergency_file=lambda: False,
        book_supplier=lambda: c["book"],
        configuration_valid=lambda: True,
    )
    return {**c, "decision": decision, "executor": engine, "execution_store": store}
