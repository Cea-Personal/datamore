from typing import Literal, Self

from pydantic import Field, model_validator

from codex_trading.intelligence.models import (
    Direction,
    FundamentalBundle,
    IntelligencePolicy,
    MarketOutlook,
    Regime,
)
from codex_trading.models import Digest, ExecutionMode, Model, Symbol, Text, UtcTime
from codex_trading.mt5.schemas import (
    AccountSnapshot,
    BrokerQuote,
    ConnectionHealth,
    TradingSpecification,
)
from codex_trading.mt5.sessions import VerifiedSchedule
from codex_trading.strategies.models import (
    ExecutionCosts,
    StrategyManifest,
    StrategyValidation,
    TradeCandidate,
)


class AssurancePolicy(Model):
    policy_id: Text = "stage4-empirical-v1"
    expected_account_ref: Digest | None = None
    expected_server_ref: Digest | None = None
    max_spread_points: dict[Symbol, float] = Field(default_factory=dict)
    min_reward_risk: float = Field(default=1.5, gt=0)
    quote_max_age_seconds: int = Field(default=5, ge=1, le=60)
    entry_trigger_max_delay_seconds: int = Field(default=5, ge=1, le=60)
    cost_max_age_hours: int = Field(default=24, ge=1, le=168)
    health_max_age_seconds: int = Field(default=5, ge=1, le=60)
    specification_max_age_seconds: int = Field(default=300, ge=1, le=3600)
    evidence_max_age_days: int = Field(default=90, ge=1, le=365)
    holdout_max_age_days: int = Field(default=90, ge=1, le=365)
    min_oos_trades: int = Field(default=50, ge=20)
    min_conditional_trades: int = Field(default=50, ge=20)
    min_holdout_periods: int = Field(default=2, ge=1)
    min_profit_factor: float = Field(default=1.2, gt=1)
    min_average_payoff_ratio: float = Field(default=0.5, gt=0)
    max_drawdown_fraction: float = Field(default=0.1, gt=0, lt=1)
    event_guard_minutes: int = Field(default=30, ge=0, le=240)
    bootstrap_block_size: int = Field(default=5, ge=2, le=50)
    bootstrap_samples: int = Field(default=1000, ge=200, le=5000)
    minimum_bootstrap_blocks: int = Field(default=10, ge=5, le=100)
    uncertainty_level: float = Field(default=0.95, ge=0.9, le=0.99)
    bootstrap_seed: int = Field(default=1741, ge=0)
    require_positive_ev_lower_bound: bool = True
    require_probability_for_approval: bool = False
    a_requires_probability: bool = True
    a_min_conditional_trades: int = Field(default=200, ge=100)
    a_min_holdout_periods: int = Field(default=3, ge=2)

    @model_validator(mode="after")
    def limits(self) -> Self:
        if any(value < 0 for value in self.max_spread_points.values()):
            raise ValueError("spread limits must be nonnegative")
        if (
            self.a_min_conditional_trades < self.min_conditional_trades
            or self.a_min_holdout_periods < self.min_holdout_periods
        ):
            raise ValueError("A sample threshold cannot be weaker than base policy")
        return self


class CurrentCosts(Model):
    account_ref: Digest
    server_ref: Digest
    broker_symbol: Text
    observed_at: UtcTime
    valid_until: UtcTime
    costs: ExecutionCosts

    @model_validator(mode="after")
    def interval(self) -> Self:
        if self.valid_until <= self.observed_at:
            raise ValueError("current costs need positive validity")
        return self


class ExecutionInputs(Model):
    account: AccountSnapshot | None = None
    quote: BrokerQuote | None = None
    specification: TradingSpecification | None = None
    health: ConnectionHealth | None = None
    schedule: VerifiedSchedule | None = None
    costs: CurrentCosts | None = None


class ProbabilityModelClaim(Model):
    """Untrusted external claim retained for audit; never used as a prediction."""

    model_id: Text
    version: Text
    artifact_sha256: Digest
    prediction: float = Field(ge=0, le=1)
    calibrated: bool
    outcome_definition: Text
    generated_at: UtcTime


class AssuranceRequest(Model):
    candidate: TradeCandidate
    context: MarketOutlook
    fundamentals: FundamentalBundle | None = None
    execution: ExecutionInputs = Field(default_factory=ExecutionInputs)
    probability_claim: ProbabilityModelClaim | None = None


class EvidenceSummary(Model):
    reference: Digest | None = None
    development_trades: int = 0
    out_of_sample_trades: int = 0
    conditional_trades: int = 0
    holdout_periods: int = 0
    historical_win_rate: float | None = None
    historical_win_rate_interval: tuple[float, float] | None = None
    average_win: float | None = None
    average_loss: float | None = None
    average_payoff_ratio: float | None = None
    profit_factor: float | None = None
    max_drawdown_fraction: float | None = None
    observed_net_expectancy: float | None = None
    source_created_at: UtcTime | None = None
    source_expires_at: UtcTime | None = None


class ExpectedValue(Model):
    unit: Literal["INITIAL_STOP_RISK_R"] = "INITIAL_STOP_RISK_R"
    samples: int = Field(ge=0)
    expected_net_return: float | None
    uncertainty_interval: tuple[float, float] | None
    uncertainty_level: float
    bootstrap_blocks: int
    observed_outcomes_sha256: Digest | None
    method: str = (
        "Observed R with conservative entry/target/cost stress; "
        "no improvement over historical net R; moving-block bootstrap"
    )


class ProbabilityReview(Model):
    status: Literal["PROBABILITY_NOT_ESTABLISHED"] = "PROBABILITY_NOT_ESTABLISHED"
    conditional_probability: None = None
    model_reference: Digest | None = None
    reasons: tuple[Text, ...] = (
        "No independently validated calibrated outcome model is installed",
    )
    outcome_definition: str = (
        "Target before stop or holding limit; partial/time-based outcomes are not binary wins"
    )


class AssuranceReport(Model):
    report_id: Digest
    input_sha256: Digest
    policy_sha256: Digest
    manifest_sha256: Digest
    implementation_sha256: Digest
    assessed_at: UtcTime
    valid_until: UtcTime
    mode: ExecutionMode
    signal_id: Digest
    instrument: Symbol
    strategy_id: Text
    strategy_version: Text
    direction: Direction
    regime: Regime
    entry_conditions: tuple[Text, ...]
    entry_zone: tuple[float, float]
    current_entry: float | None
    stop_loss: float
    targets: tuple[float, ...]
    reward_risk: float | None
    evidence: EvidenceSummary
    probability: ProbabilityReview
    expected_value: ExpectedValue
    layers: dict[str, tuple[str, ...]]
    data_quality: tuple[str, ...]
    execution_conditions: dict[str, float | str | None]
    confidence_rating: Literal["A", "B", "C", "BLOCKED"]
    decision: Literal["APPROVE_FOR_RISK_REVIEW", "REJECT", "MONITOR", "PAPER_ONLY"]
    reasons: tuple[Text, ...] = Field(min_length=1)
    evidence_references: tuple[Digest, ...]
    source_timestamps: dict[str, UtcTime]
    executable: Literal[False] = False
    limitations: tuple[Text, ...]

    @model_validator(mode="after")
    def no_execution(self) -> Self:
        if self.valid_until < self.assessed_at:
            raise ValueError("result validity cannot precede assessment")
        if self.decision == "APPROVE_FOR_RISK_REVIEW" and (
            self.mode == ExecutionMode.LIVE
            or self.confidence_rating not in {"A", "B"}
            or any(self.layers.values())
            or self.data_quality
        ):
            raise ValueError("risk review requires all assurance gates")
        return self


class AuditEnvelope(Model):
    request: AssuranceRequest
    manifest: StrategyManifest
    evidence_records: tuple[StrategyValidation, ...]
    policy: AssurancePolicy
    intelligence_policy: IntelligencePolicy
    report: AssuranceReport
