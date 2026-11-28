from datetime import timedelta
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import Field, field_validator, model_validator

from codex_trading.models import Digest, Model, Symbol, Text, UtcTime
from codex_trading.mt5.schemas import Timeframe

ToolName = Literal[
    "get_market_data",
    "get_market_context",
    "get_key_levels",
    "get_market_structure",
    "get_liquidity_zones",
    "get_market_regime",
    "get_approved_strategies",
    "get_active_setups",
    "get_strategy_performance",
    "get_account_risk",
    "get_open_positions",
    "get_trade_history",
    "get_system_health",
]
TOOLS: tuple[ToolName, ...] = (
    "get_market_data",
    "get_market_context",
    "get_key_levels",
    "get_market_structure",
    "get_liquidity_zones",
    "get_market_regime",
    "get_approved_strategies",
    "get_active_setups",
    "get_strategy_performance",
    "get_account_risk",
    "get_open_positions",
    "get_trade_history",
    "get_system_health",
)
MARKET_TOOLS = frozenset(TOOLS[:9])


class ReadArguments(Model):
    symbol: Symbol | None = None
    timeframe: Timeframe | None = None
    limit: int = Field(default=100, ge=1, le=500, strict=True)


class ReadDatum(Model):
    tool: ToolName
    symbol: Symbol | None = None
    timeframe: Timeframe | None = None
    as_of: UtcTime
    valid_until: UtcTime
    provenance: tuple[Text, ...] = Field(min_length=1)
    issues: tuple[Text, ...] = ()
    data: dict[str, Any]


class ReadSnapshot(Model):
    schema_version: Literal[1] = 1
    generated_at: UtcTime
    valid_until: UtcTime
    datasets: tuple[ReadDatum, ...] = Field(max_length=100)

    @model_validator(mode="after")
    def boundaries(self) -> Self:
        if not self.generated_at < self.valid_until <= self.generated_at + timedelta(seconds=60):
            raise ValueError("snapshot validity must be at most sixty seconds")
        keys = [(d.tool, d.symbol, d.timeframe) for d in self.datasets]
        if len(set(keys)) != len(keys) or any(d.as_of > self.generated_at for d in self.datasets):
            raise ValueError("duplicate or future snapshot data")
        return self


class SignedSnapshot(Model):
    snapshot: ReadSnapshot
    signature: Digest


class Principal(Model):
    principal_id: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    token_sha256: Digest
    tools: tuple[ToolName, ...]


class BridgeConfig(Model):
    snapshot_path: Path
    audit_path: Path = Path("var/ai-read-audit.sqlite3")
    principals: tuple[Principal, ...] = ()
    requests_per_minute: int = Field(default=120, ge=10, le=300)
    max_snapshot_bytes: int = Field(default=16_000_000, ge=1024, le=32_000_000)

    @field_validator("audit_path", mode="before")
    @classmethod
    def path_default(cls, value: object) -> object:
        return str(value) if isinstance(value, Path) else value

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len({p.token_sha256 for p in self.principals}) != len(self.principals) or len(
            {p.principal_id for p in self.principals}
        ) != len(self.principals):
            raise ValueError("duplicate bridge principal")
        return self
