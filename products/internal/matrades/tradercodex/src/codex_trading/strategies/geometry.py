"""The same outward broker-price rounding for historical and current candidates."""

from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from codex_trading.intelligence.models import Direction
from codex_trading.strategies.models import TradeCandidate


def normalize_brackets(candidate: TradeCandidate, tick_size: Decimal) -> TradeCandidate:
    if not tick_size.is_finite() or tick_size <= 0:
        raise ValueError("positive finite broker tick size required")
    units = [Decimal(str(p)) / tick_size for p in (candidate.stop_loss, *candidate.targets)]
    if all(abs(u - u.to_integral_value()) <= Decimal("0.0000001") for u in units):
        return candidate  # Preserve already approved geometry, including harmless float noise.
    long = candidate.direction == Direction.BULLISH

    def rounded(value: float, up: bool) -> float:
        units = Decimal(str(value)) / tick_size
        if abs(units - units.to_integral_value()) <= Decimal("0.0000001"):
            return float(units.to_integral_value() * tick_size)
        return float(
            (Decimal(str(value)) / tick_size).to_integral_value(
                rounding=ROUND_CEILING if up else ROUND_FLOOR
            )
            * tick_size
        )

    stop = rounded(candidate.stop_loss, not long)
    targets = tuple(rounded(t, long) for t in candidate.targets)
    payload = candidate.model_dump()
    payload.update(
        stop_loss=stop,
        targets=targets,
        reward_risk=abs(targets[-1] - candidate.entry) / abs(candidate.entry - stop),
    )
    return TradeCandidate.model_validate(payload)
