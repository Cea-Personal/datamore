from datetime import datetime
from enum import StrEnum
from math import isclose
from typing import Self

from pydantic import Field, model_validator

from codex_trading.intelligence.models import Direction, Regime
from codex_trading.models import Digest, ExecutionMode, Model, Symbol, Text, UtcTime


class StrategyState(StrEnum):
    DRAFT = "DRAFT"
    BACKTESTED = "BACKTESTED"
    VALIDATED = "VALIDATED"
    PAPER = "PAPER"
    DEMO = "DEMO"
    APPROVED_LIVE = "APPROVED_LIVE"
    SUSPENDED = "SUSPENDED"
    RETIRED = "RETIRED"


class Family(StrEnum):
    TREND_PULLBACK = "TREND_PULLBACK"
    LEVEL_REJECTION = "KEY_LEVEL_REJECTION"
    SWEEP_SHIFT = "LIQUIDITY_SWEEP_STRUCTURE_SHIFT"
    BOS_RETEST = "BOS_RETEST"
    BREAKOUT = "BREAKOUT_CONTINUATION"
    MEAN_REVERSION = "MEAN_REVERSION"


class RuleParameters(Model):
    stop_atr_buffer: float = Field(default=0.2, gt=0, le=2)
    target_r_multiple: float = Field(default=2, ge=1, le=10)
    entry_tolerance_atr: float = Field(default=0.25, gt=0, le=2)
    max_holding_bars: int = Field(default=16, ge=1, le=500)
    expiry_bars: int = Field(default=2, ge=1, le=10)
    event_lookback_bars: int = Field(default=4, ge=1, le=20)
    max_level_distance_atr: float = Field(default=0.5, gt=0, le=5)
    min_relative_volume: float = Field(default=1, gt=0, le=10)
    partial_fraction: float = Field(default=0, ge=0, lt=1)
    partial_at_r: float = Field(default=1, gt=0)
    trailing_atr: float | None = Field(default=None, gt=0)


class StrategySpec(Model):
    strategy_id: Text
    version: Text
    family: Family
    state: StrategyState = StrategyState.DRAFT
    symbols: tuple[Symbol, ...] = Field(min_length=1)
    regimes: tuple[Regime, ...] = Field(min_length=1)
    sessions: tuple[str, ...] = Field(min_length=1)
    parameters: RuleParameters = Field(default_factory=RuleParameters)
    required_conditions: tuple[Text, ...] = Field(min_length=1)
    confirmation_rules: tuple[Text, ...] = Field(min_length=1)
    entry_trigger: Text
    entry_order_type: str = "MARKET_NEXT_OPEN"
    stop_method: Text
    target_method: Text
    trailing_method: Text
    invalidation_rules: tuple[Text, ...] = Field(min_length=1)
    validation_references: tuple[Digest, ...] = ()

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.entry_order_type != "MARKET_NEXT_OPEN":
            raise ValueError("this version only implements closed-confirmation/next-open entries")
        if len(set(self.symbols)) != len(self.symbols) or Regime.UNKNOWN in self.regimes:
            raise ValueError("unique instruments and known regimes required")
        if (
            self.state not in {StrategyState.DRAFT, StrategyState.SUSPENDED, StrategyState.RETIRED}
            and not self.validation_references
        ):
            raise ValueError("post-draft states require explicit historical evidence references")
        return self


class Authorization(Model):
    strategy_id: Text
    version: Text
    specification_sha256: Digest
    symbol: Symbol
    mode: ExecutionMode
    approved_at: UtcTime
    expires_at: UtcTime
    operator_reference: Text
    validation_sha256: Digest

    @model_validator(mode="after")
    def boundaries(self) -> Self:
        if self.mode == ExecutionMode.LIVE:
            raise ValueError("LIVE authorization is disabled")
        if self.expires_at <= self.approved_at:
            raise ValueError("authorization needs a validity interval")
        return self


class StrategyManifest(Model):
    schema_version: int = Field(default=1, ge=1, le=1)
    strategies: tuple[StrategySpec, ...] = ()
    authorizations: tuple[Authorization, ...] = ()

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len({(s.strategy_id, s.version) for s in self.strategies}) != len(self.strategies):
            raise ValueError("duplicate strategy version")
        if len({(a.strategy_id, a.version, a.symbol, a.mode) for a in self.authorizations}) != len(
            self.authorizations
        ):
            raise ValueError("duplicate activation scope")
        return self


class TradeCandidate(Model):
    signal_id: Digest
    symbol: Symbol
    strategy_id: Text
    strategy_version: Text
    specification_sha256: Digest
    regime: Regime
    session: Text
    direction: Direction
    entry_trigger: Text
    order_type: str
    entry: float = Field(gt=0)
    entry_low: float = Field(gt=0)
    entry_high: float = Field(gt=0)
    stop_loss: float = Field(gt=0)
    targets: tuple[float, ...] = Field(min_length=1)
    reward_risk: float = Field(gt=0)
    signal_at: UtcTime
    expires_at: UtcTime
    market_report_id: Digest
    evidence: tuple[Text, ...] = Field(min_length=1)
    observation_hashes: tuple[Digest, ...] = Field(min_length=1)
    historical_evidence: tuple[Digest, ...]
    validation_status: StrategyState
    conditions: dict[str, float | str | None]
    research_only: bool = True
    executable: bool = False  # Only future assurance AND portfolio gates can authorize execution.

    @model_validator(mode="after")
    def geometry(self) -> Self:
        if self.executable or self.direction == Direction.UNKNOWN:
            raise ValueError("strategy candidates never authorize execution")
        if self.expires_at <= self.signal_at or not self.entry_low <= self.entry <= self.entry_high:
            raise ValueError("invalid candidate timing/range")
        valid = (
            self.stop_loss < self.entry < min(self.targets)
            if self.direction == Direction.BULLISH
            else max(self.targets) < self.entry < self.stop_loss
        )
        if not valid or any(price <= 0 for price in self.targets):
            raise ValueError("invalid protective geometry")
        expected = abs(self.targets[-1] - self.entry) / abs(self.entry - self.stop_loss)
        if abs(expected - self.reward_risk) > 1e-8:
            raise ValueError("reward/risk must match proposed geometry")
        return self


class SelectionResult(Model):
    as_of: UtcTime
    candidates: tuple[TradeCandidate, ...]
    rejections: dict[str, tuple[str, ...]]


class VerificationPeriod(Model):
    start: UtcTime
    end: UtcTime

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.start >= self.end:
            raise ValueError("increasing period required")
        return self


class VerificationPlan(Model):
    development: VerificationPeriod
    out_of_sample: VerificationPeriod
    walk_forward: tuple[VerificationPeriod, ...] = ()
    criteria_reference: Text
    min_oos_trades: int = Field(ge=20)
    min_profit_factor: float = Field(gt=1)
    max_drawdown_fraction: float = Field(gt=0, lt=1)
    declared_at: UtcTime

    @model_validator(mode="after")
    def chronological(self) -> Self:
        if self.development.end > self.out_of_sample.start:
            raise ValueError("predeclared chronological development/OOS periods required")
        previous = self.out_of_sample.end
        for period in self.walk_forward:
            if period.start < previous:
                raise ValueError("walk-forward holdouts must be nonoverlapping and later")
            previous = period.end
        return self


class ExecutionCosts(Model):
    account_currency: Text
    quote_currency: Text
    contract_size: float = Field(gt=0)
    point: float = Field(gt=0)
    tick_size: float = Field(gt=0)
    volume_step: float = Field(gt=0)
    volume_min: float = Field(gt=0)
    volume_max: float = Field(gt=0)
    lots: float = Field(gt=0)
    cash: float = Field(gt=0)
    margin_fraction: float = Field(gt=0, le=1)
    fallback_spread_points: float = Field(ge=0)
    commission_bps_per_side: float = Field(ge=0)
    commission_per_lot_per_side: float = Field(ge=0)
    slippage_bps_per_side: float = Field(ge=0)
    swap_long_per_lot_day: float
    swap_short_per_lot_day: float
    triple_swap_weekday: int = Field(ge=0, le=6)
    rollover_timezone: Text
    rollover_hour: int = Field(ge=0, le=23)
    rollover_weekdays: tuple[int, ...] = Field(min_length=1)
    verified: bool = False
    reference: Text

    @model_validator(mode="after")
    def supported(self) -> Self:
        from zoneinfo import ZoneInfo

        ZoneInfo(self.rollover_timezone)
        if len(set(self.rollover_weekdays)) != len(self.rollover_weekdays) or any(
            day not in range(7) for day in self.rollover_weekdays
        ):
            raise ValueError("unique broker-verified rollover weekdays required")
        if self.account_currency != self.quote_currency or self.quote_currency != "USD":
            raise ValueError(
                "initial verification requires USD quote/account; no implicit conversion"
            )
        if not self.volume_min <= self.lots <= self.volume_max:
            raise ValueError("verification lots violate broker limits")
        if abs(self.lots / self.volume_step - round(self.lots / self.volume_step)) > 1e-8:
            raise ValueError("lots must match broker increment")
        return self


class TradeOutcome(Model):
    signal_id: Digest
    entered_at: UtcTime
    exited_at: UtcTime
    direction: Direction
    entry: float = Field(gt=0)
    exit: float = Field(gt=0)
    lots: float = Field(gt=0)
    gross_pnl: float
    trading_costs: float
    net_pnl: float
    initial_risk: float = Field(gt=0)
    net_r: float
    outcome: str
    session: str
    regime: Regime
    partial_exits: int = Field(ge=0)
    ambiguous: bool

    @model_validator(mode="after")
    def accounting(self) -> Self:
        if (
            self.exited_at < self.entered_at
            or self.direction == Direction.UNKNOWN
            or not isclose(self.net_pnl, self.gross_pnl - self.trading_costs, abs_tol=1e-7)
            or not isclose(self.net_r, self.net_pnl / self.initial_risk, abs_tol=1e-7)
        ):
            raise ValueError("inconsistent trade accounting or timing")
        return self


class Performance(Model):
    trades: int = Field(ge=0)
    win_rate: float | None
    average_win: float | None
    average_loss: float | None
    net_expectancy: float | None
    profit_factor: float | None
    max_drawdown_fraction: float
    trades_per_day: float
    mean_net_r: float | None
    average_payoff_ratio: float | None
    total_costs: float


class VerificationWindow(Model):
    period: VerificationPeriod
    outcomes: tuple[TradeOutcome, ...]
    metrics: Performance
    by_session: dict[str, Performance]
    by_regime: dict[Regime, Performance]
    issues: tuple[str, ...]
    equity: tuple[float, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_signals(self) -> Self:
        if len({t.signal_id for t in self.outcomes}) != len(self.outcomes):
            raise ValueError("partial exits must be grouped; duplicate signal outcomes forbidden")
        if [t.entered_at for t in self.outcomes] != sorted(t.entered_at for t in self.outcomes):
            raise ValueError("verification outcomes must retain chronological order")
        return self


class ValidationContext(Model):
    """Development-only execution/level envelope; absent on older evidence."""

    max_spread_points: float = Field(ge=0)
    level_distance_atr_bounds: tuple[float, float] | None = None
    event_guard_minutes: int = Field(ge=0)
    required_event_state: str = "NO_PROHIBITED_EVENT_IN_COVERED_WINDOW"
    liquidity_measure: str = "RELATIVE_TICK_VOLUME_PROXY"

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if (
            self.level_distance_atr_bounds is not None
            and not 0 <= self.level_distance_atr_bounds[0] <= self.level_distance_atr_bounds[1]
        ):
            raise ValueError("ordered nonnegative level-distance envelope required")
        return self


class StrategyValidation(Model):
    report_sha256: Digest
    strategy_id: Text
    strategy_version: Text
    specification_sha256: Digest
    symbol: Symbol
    created_at: UtcTime
    expires_at: UtcTime
    data_sha256: Digest
    data_provider: Text
    code_sha256: Digest
    costs: ExecutionCosts
    plan: VerificationPlan
    development: VerificationWindow
    out_of_sample: VerificationWindow
    walk_forward: tuple[VerificationWindow, ...]
    condition_bounds: dict[str, tuple[float, float]]
    validation_context: ValidationContext | None = None
    data_quality_issues: tuple[str, ...]
    reliable: bool
    passed: bool
    limitations: tuple[Text, ...]

    @model_validator(mode="after")
    def boundaries(self) -> Self:
        end = (
            self.plan.walk_forward[-1].end
            if self.plan.walk_forward
            else self.plan.out_of_sample.end
        )
        if end > self.created_at or self.expires_at <= self.created_at:
            raise ValueError("evidence must be collected after holdouts and have positive validity")
        if (
            self.development.period != self.plan.development
            or self.out_of_sample.period != self.plan.out_of_sample
            or tuple(w.period for w in self.walk_forward) != self.plan.walk_forward
        ):
            raise ValueError("evidence periods do not match predeclared plan")
        trades = [
            t
            for w in (self.development, self.out_of_sample, *self.walk_forward)
            for t in w.outcomes
        ]
        if len({t.signal_id for t in trades}) != len(trades):
            raise ValueError("signal reused across chronological partitions")
        for window in (self.development, self.out_of_sample, *self.walk_forward):
            if any(
                not window.period.start <= trade.entered_at <= trade.exited_at < window.period.end
                for trade in window.outcomes
            ):
                raise ValueError("trade straddles a verification partition")
        if any(low > high for low, high in self.condition_bounds.values()):
            raise ValueError("invalid development condition envelope")
        return self

    def available(self, as_of: datetime) -> bool:
        return self.created_at <= as_of < self.expires_at
