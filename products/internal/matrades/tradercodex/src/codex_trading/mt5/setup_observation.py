"""Read-only setup evidence; never assigns policy limits or verifies unknown fees."""

import argparse
import json
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np

from codex_trading.config import Settings
from codex_trading.models import Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.errors import MT5Error
from codex_trading.mt5.schemas import Timeframe, TradingSpecification

FRAMES = (Timeframe.D1, Timeframe.H4, Timeframe.H1, Timeframe.M15, Timeframe.M5)


def validate_sampling(samples: int, interval: float) -> None:
    if not 1 <= samples <= 720 or not 1 <= interval <= 60 or samples * interval > 3600:
        raise ValueError("bounded sampling parameters required")


def collect(
    adapter: MT5ReadOnlyAdapter,
    samples: int,
    interval: float,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    validate_sampling(samples, interval)
    started = clock()
    specs: dict[Symbol, TradingSpecification] = {}
    instruments: dict[str, Any] = {}
    opens: dict[tuple[Symbol, Timeframe], list[datetime]] = {}
    basis = adapter.broker_time_basis
    for symbol in Symbol:
        item: dict[str, Any] = {
            "frames": {},
            "spread_samples": [],
            "errors": [],
            "cost_verification": {
                "verified": False,
                "pending": ["commission", "swap_currency_and_units", "rollover_rules", "slippage"],
            },
        }
        instruments[symbol.value] = item
        try:
            spec = adapter.specification(symbol)
            specs[symbol] = spec
            item["specification"] = {
                key: value
                for key, value in spec.model_dump(mode="json").items()
                if key != "identity"
            }
            item["catalog_terms"] = next(
                row
                for row in adapter.symbol_catalog(spec.mapping.broker_symbol)
                if row["name"] == spec.mapping.broker_symbol
            )
        except MT5Error as error:
            item["errors"].append({"operation": "specification", "kind": error.kind.value})
            continue
        for frame in FRAMES:
            end = clock()
            try:
                batch = adapter.history(symbol, frame, end - frame.duration * 12, end)
                opens[symbol, frame] = [bar.time for bar in batch.candles]
                item["frames"][frame.value] = {
                    "closed_opens_utc": [bar.time.isoformat() for bar in batch.candles],
                    "broker_wall_opens": [
                        basis.encode(bar.time).replace(tzinfo=None).isoformat()
                        for bar in batch.candles
                    ],
                    "closed_at_utc": [bar.end_time(frame).isoformat() for bar in batch.candles],
                    "completeness": batch.completeness.value,
                    "issues": list(batch.issues),
                }
            except MT5Error as error:
                item["errors"].append({"operation": frame.value, "kind": error.kind.value})
    for index in range(samples):
        for symbol, spec in specs.items():
            item = instruments[symbol.value]
            try:
                quote = adapter.current_quote(symbol)
                # Read point again through the validated quote specification path if the
                # contract changed; do not mix a new tick with an old point definition.
                current = adapter.specification(symbol)
                if current.point != spec.point or current.mapping != spec.mapping:
                    item["errors"].append({"operation": "quote", "kind": "contract_changed"})
                    continue
                points = (quote.tick.ask - quote.tick.bid) / spec.point
                item["spread_samples"].append(
                    {
                        "tick_utc": quote.tick.time.isoformat(),
                        "received_utc": quote.tick.received_at.isoformat(),
                        "bid": str(quote.tick.bid),
                        "ask": str(quote.tick.ask),
                        "price_spread": str(quote.calculated_spread),
                        "calculated_points": str(points),
                        "broker_points": max(quote.broker_spread_points, current.spread_points),
                        "guard_points": str(
                            max(
                                points,
                                Decimal(quote.broker_spread_points),
                                Decimal(current.spread_points),
                            )
                        ),
                        "session": quote.session.availability.value,
                    }
                )
            except MT5Error as error:
                item["errors"].append({"operation": "quote", "kind": error.kind.value})
        if index + 1 < samples:
            sleep(interval)
    for item in instruments.values():
        rows = item["spread_samples"]
        values = [float(row["guard_points"]) for row in rows]
        item["spread_summary"] = {
            "accepted_samples": len(rows),
            "distinct_tick_timestamps": len({row["tick_utc"] for row in rows}),
            "median_points": float(np.median(values)) if values else None,
            "p95_points": float(np.percentile(values, 95)) if values else None,
            "maximum_points": max(values) if values else None,
            "recommended_limit": None,
        }
    candidates: dict[str, Any] = {}
    for frame in FRAMES:
        groups = [opens.get((symbol, frame), []) for symbol in Symbol]
        enough = all(len(group) >= 3 for group in groups)
        anchor = groups[0][0] if enough else None
        aligned = anchor is not None and all(
            (basis.encode(stamp) - basis.encode(anchor)) % frame.duration == frame.duration * 0
            for group in groups
            for stamp in group
        )
        candidates[frame.value] = {
            "candidate_utc": anchor.isoformat() if anchor and aligned else None,
            "status": "CONSISTENT_IN_OBSERVED_WINDOW" if aligned else "MISSING_OR_DIFFERENT_GRIDS",
            "broker_verified": False,
        }
    return {
        "kind": "BROKER_SETUP_OBSERVATION",
        "started_at": started.isoformat(),
        "finished_at": clock().isoformat(),
        "source": "MetaTrader5",
        "broker": adapter.identity.broker,
        "account_currency": adapter.account().currency,
        "broker_time_zone": basis.timezone,
        "instruments": instruments,
        "anchor_candidates": candidates,
        "trading_enabled": False,
        "production_configuration_changed": False,
        "notes": [
            "Anchor candidates need chart/timezone/DST confirmation; sessions may be unknown.",
            "Spread summaries describe sampled times, not approved caps or independent trials.",
            "Broker raw swap fields need unit/currency interpretation; missing fees are not zero.",
        ],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--interval-seconds", type=float, default=5)
    args = parser.parse_args(argv)
    try:
        validate_sampling(args.samples, args.interval_seconds)
        settings = Settings(_env_file=args.env_file)
        with MT5ReadOnlyAdapter(settings.mt5) as adapter:
            report = collect(adapter, args.samples, args.interval_seconds)
        root = Path("var/setup-observations")
        root.mkdir(parents=True, exist_ok=True)
        path = root / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}.json"
        with path.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
        print(json.dumps({"report": str(path), "trading_enabled": False}))
        return 0  # Produced observations, not verified fees, anchors or trading approval.
    except Exception:
        print('{"error":"BROKER_SETUP_OBSERVATION_FAILED","trading_enabled":false}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
