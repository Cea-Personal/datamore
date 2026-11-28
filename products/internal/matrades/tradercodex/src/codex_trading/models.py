"""Validated, immutable contracts. Monetary amounts use Decimal; times normalize to UTC."""

import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    return value.astimezone(UTC)


UtcTime = Annotated[datetime, AfterValidator(as_utc)]
PositiveMoney = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
NonnegativeMoney = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
Fraction = Annotated[Decimal, Field(gt=0, le=1, allow_inf_nan=False)]
Text = Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        validate_default=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )


class ExecutionMode(StrEnum):
    PAPER = "PAPER"
    DEMO = "DEMO"
    LIVE = "LIVE"


class Symbol(StrEnum):
    EURUSD = "EURUSD"
    XAUUSD = "XAUUSD"
    BTCUSD = "BTCUSD"


class Side(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class Provenance(Model):
    provider: Text
    dataset_id: Text
    record_id: Text
    observed_at: UtcTime
    received_at: UtcTime
    sha256: Digest

    @model_validator(mode="after")
    def chronological(self) -> Self:
        if self.received_at < self.observed_at:
            raise ValueError("received_at precedes observed_at")
        return self


class Quote(Model):
    symbol: Symbol
    bid: PositiveMoney
    ask: PositiveMoney
    source: Provenance

    @model_validator(mode="after")
    def valid_spread(self) -> Self:
        if self.ask < self.bid:
            raise ValueError("ask must be at least bid")
        return self


class AnalysisKind(StrEnum):
    FUNDAMENTAL = "fundamental"
    TECHNICAL = "technical"
    STRUCTURE = "structure"
    REGIME = "regime"


class AnalysisSnapshot(Model):
    kind: AnalysisKind
    symbol: Symbol
    ready: bool
    valid_until: UtcTime
    sources: tuple[Provenance, ...] = Field(min_length=1)


class MarketContext(Model):
    quote: Quote | None = None
    fundamental: AnalysisSnapshot | None = None
    technical: AnalysisSnapshot | None = None
    structure: AnalysisSnapshot | None = None
    regime: AnalysisSnapshot | None = None


class StrategyStatus(StrEnum):
    EXPERIMENTAL = "experimental"
    VALIDATED = "validated"
    APPROVED = "approved"
    RETIRED = "retired"


class StrategyDefinition(Model):
    strategy_id: Text
    version: Text
    status: StrategyStatus = StrategyStatus.EXPERIMENTAL
    symbols: tuple[Symbol, ...] = Field(min_length=1)
    entry_rule: Text
    stop_rule: Text
    target_rule: Text
    exit_rule: Text
    expiration_rule: Text
    invalidation_rule: Text
    validation_report_sha256: Digest | None = None
    operator_approval_reference: Text | None = None

    @model_validator(mode="after")
    def approval_evidence(self) -> Self:
        if len(set(self.symbols)) != len(self.symbols):
            raise ValueError("strategy symbols must be unique")
        if self.status == StrategyStatus.APPROVED and (
            not self.validation_report_sha256 or not self.operator_approval_reference
        ):
            raise ValueError(
                "approved strategies require validation and operator approval references"
            )
        return self


class SignalCandidate(Model):
    signal_id: UUID
    strategy_id: Text
    strategy_version: Text
    symbol: Symbol
    side: Side
    entry: PositiveMoney
    stop: PositiveMoney
    target: PositiveMoney
    created_at: UtcTime
    expires_at: UtcTime
    evidence: tuple[Provenance, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def price_and_time_geometry(self) -> Self:
        valid = (
            self.stop < self.entry < self.target
            if self.side == Side.BUY
            else self.target < self.entry < self.stop
        )
        if not valid:
            raise ValueError("stop and target must bracket entry in the trade direction")
        if self.expires_at <= self.created_at:
            raise ValueError("signal expiration must follow creation")
        return self


class PortfolioSnapshot(Model):
    observed_at: UtcTime
    currency: Currency
    equity: PositiveMoney
    peak_equity: PositiveMoney
    available_margin: NonnegativeMoney
    open_risk: NonnegativeMoney
    pending_risk: NonnegativeMoney
    daily_loss: NonnegativeMoney
    open_positions: int = Field(ge=0, strict=True)
    exposure_complete: bool = False
    sources: tuple[Provenance, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def peak_not_below_equity(self) -> Self:
        if self.peak_equity < self.equity:
            raise ValueError("peak equity must include current equity")
        return self


class RiskEstimate(Model):
    """Adapter-supplied account-currency estimate, bound to this signal and quote."""

    signal_id: UUID
    quote_sha256: Digest
    observed_at: UtcTime
    currency: Currency
    loss_at_stop: PositiveMoney
    transaction_cost: NonnegativeMoney
    required_margin: PositiveMoney
    sources: tuple[Provenance, ...] = Field(min_length=1)


class Reason(StrEnum):
    MISSING_SIGNAL = "missing_signal"
    UNKNOWN_STRATEGY = "unknown_strategy"
    UNAPPROVED_STRATEGY = "unapproved_strategy"
    VERSION_MISMATCH = "version_mismatch"
    SYMBOL_MISMATCH = "symbol_mismatch"
    EXPIRED_SIGNAL = "expired_signal"
    FUTURE_INPUT = "future_input"
    MISSING_QUOTE = "missing_quote"
    STALE_INPUT = "stale_input"
    MISSING_ANALYSIS = "missing_analysis"
    ANALYSIS_UNAVAILABLE = "analysis_unavailable"
    MISSING_SPREAD_POLICY = "missing_spread_policy"
    EXCESSIVE_SPREAD = "excessive_spread"
    MISSING_PORTFOLIO = "missing_portfolio"
    INCOMPLETE_EXPOSURE = "incomplete_exposure"
    MISSING_RISK_ESTIMATE = "missing_risk_estimate"
    ESTIMATE_MISMATCH = "estimate_mismatch"
    TRADE_RISK_LIMIT = "trade_risk_limit"
    TOTAL_RISK_LIMIT = "total_risk_limit"
    DAILY_LOSS_LIMIT = "daily_loss_limit"
    DRAWDOWN_LIMIT = "drawdown_limit"
    POSITION_LIMIT = "position_limit"
    INSUFFICIENT_MARGIN = "insufficient_margin"
    KILL_SWITCH = "kill_switch"
    COMPONENT_ERROR = "component_error"
    BROKER_EXECUTION_DISABLED = "broker_execution_disabled"


class Assessment(Model):
    allowed: bool
    reasons: tuple[Reason, ...] = ()

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.allowed == bool(self.reasons):
            raise ValueError("allowed assessments have no reasons; denials require reasons")
        return self


class DecisionStatus(StrEnum):
    NO_TRADE = "NO_TRADE"
    PAPER_ACCEPTED = "PAPER_ACCEPTED"


class DecisionInputs(Model):
    signal: SignalCandidate | None
    market: MarketContext
    portfolio: PortfolioSnapshot | None
    estimate: RiskEstimate | None
    kill_switch: bool

    def digest(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


class TradeDecision(Model):
    decision_id: UUID
    signal_id: UUID | None
    input_sha256: Digest
    inputs: DecisionInputs
    config_sha256: Digest
    assessed_at: UtcTime
    mode: ExecutionMode
    status: DecisionStatus
    assurance: Assessment
    portfolio_risk: Assessment
    reasons: tuple[Reason, ...]

    @model_validator(mode="after")
    def accepted_only_after_both_gates(self) -> Self:
        expected_id = self.inputs.signal.signal_id if self.inputs.signal else None
        if self.signal_id != expected_id or self.input_sha256 != self.inputs.digest():
            raise ValueError("decision must match its recorded inputs")
        if self.status == DecisionStatus.PAPER_ACCEPTED and (
            self.mode != ExecutionMode.PAPER
            or not self.assurance.allowed
            or not self.portfolio_risk.allowed
            or self.reasons
            or self.signal_id is None
        ):
            raise ValueError("paper acceptance requires a signal and both gates to pass")
        if self.status == DecisionStatus.NO_TRADE and not self.reasons:
            raise ValueError("NO_TRADE requires a reason")
        return self


class HealthStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


class ComponentHealth(Model):
    component: Text
    status: HealthStatus
    checked_at: UtcTime
