from datetime import timedelta

from codex_trading.intelligence.models import FactCategory, FeedStatus, FundamentalBundle
from codex_trading.models import Symbol
from codex_trading.strategies.replay import FundamentalSnapshot, bundle_at


def test_later_snapshot_and_future_feed_cannot_enter_earlier_replay(now):
    feed = FeedStatus(
        provider="SYNTHETIC",
        categories=(FactCategory.EMPLOYMENT,),
        symbols=(Symbol.EURUSD,),
        checked_at=now,
        valid_until=now + timedelta(minutes=30),
        coverage_start=now,
        coverage_end=now,
        coverage_kind="OBSERVATION",
        available=True,
        reference="SYNTHETIC",
    )
    old = FundamentalSnapshot(as_of=now, bundle=FundamentalBundle(feeds=(feed,)))
    later = FundamentalSnapshot(as_of=now + timedelta(minutes=10), bundle=FundamentalBundle())
    assert not bundle_at((old, later), now - timedelta(seconds=1)).feeds
    assert bundle_at((old, later), now + timedelta(minutes=1)).feeds == (feed,)
    assert not bundle_at((old, later), now + timedelta(minutes=11)).feeds
    future = old.model_copy(
        update={
            "bundle": FundamentalBundle(
                feeds=(feed.model_copy(update={"checked_at": now + timedelta(minutes=1)}),)
            )
        }
    )
    assert not bundle_at((future,), now).feeds
