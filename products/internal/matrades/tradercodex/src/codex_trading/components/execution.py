from typing import Never, Protocol

from codex_trading.models import ExecutionMode, Model, TradeDecision


class IntegrationDisabledError(RuntimeError):
    pass


class DemoAccountEvidence(Model):
    """Only a future broker adapter may produce evidence from a fresh account_info call."""

    account_present: bool
    expected_identity_matches: bool
    trade_mode_is_demo: bool
    trade_allowed: bool
    expert_trading_allowed: bool
    terminal_connected: bool


def require_demo_account(mode: ExecutionMode, evidence: DemoAccountEvidence | None) -> None:
    if (
        mode != ExecutionMode.DEMO
        or evidence is None
        or not all(
            (
                evidence.account_present,
                evidence.expected_identity_matches,
                evidence.trade_mode_is_demo,
                evidence.trade_allowed,
                evidence.expert_trading_allowed,
                evidence.terminal_connected,
            )
        )
    ):
        raise IntegrationDisabledError("DEMO execution requires verified demo account evidence")


class ExecutionGateway(Protocol):
    def submit(self, decision: TradeDecision) -> None: ...


class DisabledMT5Execution:
    """No MT5 import, initialization, login, or order_send exists in stage 1."""

    def submit(self, decision: TradeDecision) -> Never:
        raise IntegrationDisabledError("MT5 execution is unavailable in the foundation stage")
