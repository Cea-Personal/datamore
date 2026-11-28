from decimal import Decimal
from typing import Literal, Self

from pydantic import Field, model_validator

from codex_trading.models import Digest, ExecutionMode, Model, Symbol, Text, UtcTime
from codex_trading.mt5.schemas import AccountSnapshot, ConnectionHealth, Deal, Order, Position


class RiskTier(Model):
    drawdown: Decimal = Field(ge=0, lt=1)
    risk: Decimal = Field(ge=0, le=Decimal("0.0025"))


class PortfolioPolicy(Model):
    account_ref: Digest | None = None
    server_ref: Digest | None = None
    currency: Text = "USD"
    kill_switch: bool = True
    max_age_seconds: int = Field(default=5, ge=1, le=30)
    max_trade_risk: Decimal = Field(default=Decimal(".0025"), gt=0, le=Decimal(".0025"))
    max_total_risk: Decimal = Field(default=Decimal(".01"), gt=0, le=Decimal(".02"))
    max_instrument_risk: Decimal = Field(default=Decimal(".005"), gt=0, le=Decimal(".01"))
    max_correlated_risk: Decimal = Field(default=Decimal(".0075"), gt=0, le=Decimal(".02"))
    max_daily_loss: Decimal = Field(default=Decimal(".02"), gt=0, le=Decimal(".05"))
    max_weekly_loss: Decimal = Field(default=Decimal(".04"), gt=0, le=Decimal(".1"))
    max_drawdown: Decimal = Field(default=Decimal(".06"), gt=0, le=Decimal(".06"))
    max_margin_fraction: Decimal = Field(default=Decimal(".30"), gt=0, le=Decimal(".5"))
    max_positions: int = Field(default=3, ge=1, le=10)
    allow_duplicate_instrument: bool = False
    tiers: tuple[RiskTier, ...] = (
        RiskTier(drawdown=Decimal(0), risk=Decimal(".0025")),
        RiskTier(drawdown=Decimal(".02"), risk=Decimal(".0015")),
        RiskTier(drawdown=Decimal(".04"), risk=Decimal(".001")),
        RiskTier(drawdown=Decimal(".06"), risk=Decimal(0)),
    )
    # Conservative common USD shock cluster: offsets are never assumed to hedge.
    correlation_groups: dict[Symbol, str] = {
        Symbol.EURUSD: "USD_MACRO",
        Symbol.XAUUSD: "USD_MACRO",
        Symbol.BTCUSD: "USD_MACRO",
    }
    stress_moves: dict[Symbol, Decimal] = {
        Symbol.EURUSD: Decimal(".02"),
        Symbol.XAUUSD: Decimal(".05"),
        Symbol.BTCUSD: Decimal(".15"),
    }
    max_stress_loss: Decimal = Field(default=Decimal(".1"), gt=0, le=Decimal(".2"))
    cost_per_lot: dict[Symbol, Decimal] = Field(default_factory=dict)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if not self.tiers or self.tiers[0].drawdown != 0:
            raise ValueError("drawdown tiers must start at zero")
        if any(
            a.drawdown >= b.drawdown or a.risk < b.risk
            for a, b in zip(self.tiers, self.tiers[1:], strict=False)
        ):
            raise ValueError("tiers must tighten monotonically")
        if any(v < 0 for v in self.cost_per_lot.values()) or any(
            not 0 < v < 1 for v in self.stress_moves.values()
        ):
            raise ValueError("invalid cost/stress policy")
        return self


class BrokerBook(Model):
    account: AccountSnapshot
    health: ConnectionHealth
    positions: tuple[Position, ...]
    orders: tuple[Order, ...]
    deals: tuple[Deal, ...]
    history_start: UtcTime
    observed_at: UtcTime
    complete: bool


def book_fingerprint(book: BrokerBook) -> str:
    """Financial state identity independent of read collection timestamps."""
    import hashlib
    import json

    payload = book.model_dump(mode="json")
    payload.pop("observed_at")
    payload["account"].pop("observed_at")
    payload["health"].pop("checked_at")
    for group in ("positions", "orders", "deals"):
        for item in payload[group]:
            item.pop("observed_at")
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class RiskDecision(Model):
    decision_id: Digest
    signal_id: Digest
    assurance_id: Digest
    account_ref: Digest
    policy_sha256: Digest
    book_sha256: Digest
    mode: ExecutionMode
    assessed_at: UtcTime
    valid_until: UtcTime
    decision: Literal["RESERVED", "REJECT"]
    reasons: tuple[Text, ...]
    symbol: Symbol
    direction: Literal["BULLISH", "BEARISH"]
    volume: Decimal = Field(ge=0)
    entry: Decimal = Field(gt=0)
    stop: Decimal = Field(gt=0)
    target: Decimal = Field(gt=0)
    loss_at_stop: Decimal = Field(ge=0)
    margin: Decimal = Field(ge=0)
    cost_per_lot: Decimal = Field(default=Decimal(0), ge=0)
    equity: Decimal
    adjusted_peak_equity: Decimal
    drawdown: Decimal = Field(ge=0)
    daily_pnl: Decimal
    weekly_pnl: Decimal
    open_risk: Decimal = Field(ge=0)
    pending_risk: Decimal = Field(ge=0)
    stress_loss: Decimal = Field(ge=0)


class RiskStatus(Model):
    account_ref: Digest
    peak_equity: Decimal
    lockout: str | None
    reservation_count: int
    emergency_disabled: bool
