"""Sole foundation decision path. Both safety gates precede a durable paper decision."""

from datetime import datetime
from uuid import uuid4

from codex_trading.components.assurance import TradeAssurance, assessment
from codex_trading.components.journal import TradingJournal
from codex_trading.components.risk import PortfolioRisk
from codex_trading.models import (
    Assessment,
    DecisionInputs,
    DecisionStatus,
    Digest,
    ExecutionMode,
    MarketContext,
    PortfolioSnapshot,
    Reason,
    RiskEstimate,
    SignalCandidate,
    TradeDecision,
    as_utc,
)


class DecisionService:
    def __init__(
        self,
        assurance: TradeAssurance,
        risk: PortfolioRisk,
        journal: TradingJournal,
        mode: ExecutionMode,
        config_sha256: Digest,
    ) -> None:
        if mode == ExecutionMode.LIVE:
            raise ValueError("LIVE is disabled in this stage")
        self._assurance = assurance
        self._risk = risk
        self._journal = journal
        self._mode = mode
        self._config_sha256 = config_sha256

    def evaluate(
        self,
        signal: SignalCandidate | None,
        market: MarketContext,
        portfolio: PortfolioSnapshot | None,
        estimate: RiskEstimate | None,
        now: datetime,
        *,
        kill_switch: bool = True,
    ) -> TradeDecision:
        now = as_utc(now)
        # Validate boundary objects, including objects created via unchecked Pydantic methods.
        inputs = DecisionInputs.model_validate_json(
            DecisionInputs(
                signal=signal,
                market=market,
                portfolio=portfolio,
                estimate=estimate,
                kill_switch=kill_switch,
            ).model_dump_json()
        )
        try:
            assurance = self._assurance.assess(inputs.signal, inputs.market, now)
            assurance = Assessment.model_validate_json(assurance.model_dump_json())
        except Exception:
            assurance = assessment([Reason.COMPONENT_ERROR])
        try:
            risk = self._risk.assess(
                inputs.signal,
                inputs.market,
                inputs.portfolio,
                inputs.estimate,
                now,
                kill_switch=inputs.kill_switch,
            )
            risk = Assessment.model_validate_json(risk.model_dump_json())
        except Exception:
            risk = assessment([Reason.COMPONENT_ERROR])
        reasons = list(dict.fromkeys((*assurance.reasons, *risk.reasons)))
        # Independent coordinator guard: even an incorrectly implemented port cannot clear this.
        if kill_switch and Reason.KILL_SWITCH not in reasons:
            reasons.append(Reason.KILL_SWITCH)
        if signal is None and Reason.MISSING_SIGNAL not in reasons:
            reasons.append(Reason.MISSING_SIGNAL)
        if self._mode != ExecutionMode.PAPER:
            reasons.append(Reason.BROKER_EXECUTION_DISABLED)
        accepted = assurance.allowed and risk.allowed and not reasons
        decision = TradeDecision(
            decision_id=uuid4(),
            signal_id=signal.signal_id if signal else None,
            input_sha256=inputs.digest(),
            inputs=inputs,
            config_sha256=self._config_sha256,
            assessed_at=now,
            mode=self._mode,
            status=DecisionStatus.PAPER_ACCEPTED if accepted else DecisionStatus.NO_TRADE,
            assurance=assurance,
            portfolio_risk=risk,
            reasons=tuple(reasons),
        )
        # Any SQLite failure propagates. No success is returned without the committed audit record.
        return self._journal.append(decision)
