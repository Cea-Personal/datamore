"""Receipt-preserving historical fundamentals; retrospective news is not past evidence."""

from datetime import datetime

from codex_trading.intelligence.models import FundamentalBundle
from codex_trading.models import Model, UtcTime, as_utc


class FundamentalSnapshot(Model):
    as_of: UtcTime
    bundle: FundamentalBundle


def bundle_at(snapshots: tuple[FundamentalSnapshot, ...], cutoff: datetime) -> FundamentalBundle:
    cutoff = as_utc(cutoff)
    eligible = [s for s in snapshots if s.as_of <= cutoff]
    if not eligible:
        return FundamentalBundle()
    current = max(eligible, key=lambda s: s.as_of).bundle
    return FundamentalBundle(
        facts=tuple(
            f
            for f in current.facts
            if f.source.received_at <= cutoff and f.source.observed_at <= cutoff
        ),
        feeds=tuple(f for f in current.feeds if f.checked_at <= cutoff),
    )
