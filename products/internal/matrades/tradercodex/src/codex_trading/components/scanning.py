from datetime import datetime
from typing import Protocol

from codex_trading.models import SignalCandidate


class SetupScanner(Protocol):
    def scan(self, as_of: datetime) -> tuple[SignalCandidate, ...]: ...
