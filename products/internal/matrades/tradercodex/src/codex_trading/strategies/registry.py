"""Read-only, operator-owned version/authorization manifest; no promotion endpoint."""

import hashlib
from pathlib import Path

from codex_trading.intelligence.models import Regime
from codex_trading.models import Symbol
from codex_trading.strategies.models import Family, StrategyManifest, StrategySpec


def specification_digest(spec: StrategySpec) -> str:
    # State/evidence are governance metadata, never strategy parameters.
    return hashlib.sha256(
        spec.model_dump_json(exclude={"state", "validation_references"}).encode()
    ).hexdigest()


class StrategyCatalog:
    def __init__(self, manifest: StrategyManifest) -> None:
        self.manifest = StrategyManifest.model_validate(manifest.model_dump())

    @classmethod
    def load(cls, path: Path) -> "StrategyCatalog":
        # Research artifacts never become runtime configuration through directory scanning.
        if "research" in path.resolve().parts:
            raise ValueError("runtime strategy manifest must be operator-owned outside research")
        return cls(StrategyManifest.model_validate_json(path.read_text(encoding="utf-8")))

    def get(self, strategy_id: str, version: str) -> StrategySpec | None:
        return next(
            (
                s
                for s in self.manifest.strategies
                if s.strategy_id == strategy_id and s.version == version
            ),
            None,
        )


def draft_manifest() -> StrategyManifest:
    specs = []
    for family in Family:
        regimes = (
            (Regime.RANGING,)
            if family == Family.MEAN_REVERSION
            else (
                (Regime.BULLISH, Regime.BEARISH, Regime.RANGING)
                if family in {Family.LEVEL_REJECTION, Family.SWEEP_SHIFT}
                else (Regime.BULLISH, Regime.BEARISH)
            )
        )
        specs.append(
            StrategySpec(
                strategy_id=family.value.lower().replace("_", "-"),
                version="1.0.0",
                family=family,
                symbols=tuple(Symbol),
                regimes=regimes,
                sessions=("LONDON", "NEW_YORK"),
                required_conditions=(
                    "Closed, valid synchronized D1/H4/H1/M15 context",
                    "Exact family rules in strategies/rules.py; configured known session",
                ),
                confirmation_rules=(
                    "M15 close confirms objective pattern; M5 may refine but cannot override",
                ),
                entry_trigger=(
                    "Family predicate on closed M15; next available open "
                    "within ATR-bounded entry range"
                ),
                stop_method="Beyond setup candle/level extreme plus configured ATR buffer",
                target_method="Fixed configured reward/risk multiple from proposed entry and stop",
                trailing_method=(
                    "None unless trailing_atr configured; tighten only on subsequent closed bars"
                ),
                invalidation_rules=(
                    "Expiration, opposite structure, unavailable/conflicting context "
                    "or invalid protective geometry",
                ),
            )
        )
    return StrategyManifest(strategies=tuple(specs))
