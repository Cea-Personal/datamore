from typing import Protocol

from codex_trading.components.market_data import DatasetReference
from codex_trading.models import (
    Digest,
    Model,
    NonnegativeMoney,
    StrategyDefinition,
    Text,
    UtcTime,
)


class CostAssumptions(Model):
    """No free-trading defaults; units and financing assumptions must be documented."""

    spread_bps: NonnegativeMoney
    commission_bps_per_side: NonnegativeMoney
    slippage_bps_per_side: NonnegativeMoney
    financing_model: Text


class ValidationReport(Model):
    strategy_id: Text
    strategy_version: Text
    created_at: UtcTime
    dataset: DatasetReference
    costs: CostAssumptions
    code_sha256: Digest
    report_sha256: Digest
    passed_research_criteria: bool
    # A report does not confer production approval, even when criteria pass.


class StrategyResearcher(Protocol):
    def validate(
        self,
        strategy: StrategyDefinition,
        dataset: DatasetReference,
        costs: CostAssumptions,
    ) -> ValidationReport: ...
