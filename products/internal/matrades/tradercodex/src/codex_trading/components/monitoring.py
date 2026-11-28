from typing import Never, Protocol

from codex_trading.components.execution import IntegrationDisabledError
from codex_trading.models import ComponentHealth


class HealthCheck(Protocol):
    def check(self) -> ComponentHealth: ...


class OperationalNotifier(Protocol):
    def notify(self, health: ComponentHealth) -> None: ...


class DisabledTelegramNotifier:
    """Telegram Bot API port only. No outbound messages or token use in this stage."""

    def notify(self, health: ComponentHealth) -> Never:
        raise IntegrationDisabledError("Telegram delivery is unavailable in the foundation stage")
