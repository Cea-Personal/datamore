from typing import Protocol

from codex_trading.models import Model, PortfolioSnapshot, PositiveMoney, Text


class ProtectiveAction(Model):
    position_reference: Text
    new_stop: PositiveMoney
    rule_reference: Text


class PositionManager(Protocol):
    """Plans only; later execution must pass assurance and portfolio risk again."""

    def plan_protection(self, portfolio: PortfolioSnapshot) -> tuple[ProtectiveAction, ...]: ...
