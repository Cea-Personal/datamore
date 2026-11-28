from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, model_validator

from packages.shared.domain_types import AssetClass, AwareDateTime, InstrumentType, utc_now


class ResearchState(StrEnum):
    RUNNING = "RUNNING"
    READY = "READY"
    DEGRADED = "DEGRADED"
    NO_TRADE = "NO_TRADE"
    APPROVED = "APPROVED"


class EconomicEvent(BaseModel):
    name: str
    currency: str
    impact: str
    scheduled_at: AwareDateTime
    source: str
    # UNKNOWN timestamps bound an uncertainty window, not a claimed release time.
    time_precision: Literal["EXACT", "DAY", "UNKNOWN"] = "EXACT"
    scheduled_until: AwareDateTime | None = None
    source_time_label: str | None = None
    source_calendar_date: date | None = None

    @model_validator(mode="after")
    def unknown_timing_needs_window(self):
        if self.time_precision == "UNKNOWN" and (
            self.scheduled_until is None or self.scheduled_until <= self.scheduled_at
        ):
            raise ValueError("Unknown event timing requires a bounded uncertainty window")
        return self


class MarketFingerprint(BaseModel):
    instrument: str
    regime: str
    volatility: float
    trend: float
    liquidity: float
    observed_at: AwareDateTime


class RankedMarket(BaseModel):
    instrument: str
    category: str
    score: float
    evidence: list[str]
    fresh: bool
    asset_class: AssetClass | None = None
    instrument_type: InstrumentType | None = None
    venue_instrument_id: UUID | None = None
    specification_version_id: UUID | None = None
    source_cut_id: str | None = None


class ResearchRun(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    owner_id: UUID
    state: ResearchState = ResearchState.RUNNING
    candidates: list[RankedMarket] = []
    created_at: AwareDateTime = Field(default_factory=utc_now)
    source_versions: dict[str, str] = {}
    matrix_version: int | None = None
    lane_results: list[dict[str, object]] = []


class MarketSelection(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    run_id: UUID
    owner_id: UUID
    version: int = 1
    selected: dict[str, str]
    state: ResearchState = ResearchState.READY
