import hashlib
import json
from datetime import timedelta

import pytest
from pydantic import SecretStr

from codex_trading.ai.adapter import ReadOnlyTradingAdapter
from codex_trading.ai.models import TOOLS, BridgeConfig, Principal
from codex_trading.ai.publisher import projection
from codex_trading.ai.snapshot import publish
from codex_trading.execution.store import ExecutionStore
from codex_trading.intelligence.models import BarSeries
from codex_trading.models import Symbol
from codex_trading.mt5.schemas import Candle, Timeframe
from codex_trading.operations.monitoring import REQUIRED_HEALTH, OperationsStore
from tests.portfolio.conftest import assurance_case as assurance_case
from tests.portfolio.conftest import context_for as context_for
from tests.portfolio.conftest import costs as costs
from tests.portfolio.conftest import risk_case as risk_case
from tests.portfolio.conftest import spec_for as spec_for


@pytest.fixture
def bridge_case(risk_case, tmp_path):
    c, now = risk_case, risk_case["now"]
    c["risk_engine"]().observe(c["book"], now)
    state = ExecutionStore(tmp_path / "execution.sqlite3")
    ops = OperationsStore(tmp_path / "operations.sqlite3")
    for component in REQUIRED_HEALTH:
        ops.health(component, "OK", "SYNTHETIC_TEST_ONLY", now)
    state.status("portfolio", now, c["book"].model_dump_json())
    bars = []
    for symbol in Symbol:
        ctx = c["request"].context
        ctx = ctx.model_copy(
            update={
                "symbol": symbol,
                "fundamentals": ctx.fundamentals.model_copy(update={"symbol": symbol}),
                "frames": tuple(f.model_copy(update={"symbol": symbol}) for f in ctx.frames),
                "significant_levels": tuple(
                    level.model_copy(update={"symbol": symbol}) for level in ctx.significant_levels
                ),
                "liquidity_zones": tuple(
                    level.model_copy(update={"symbol": symbol}) for level in ctx.liquidity_zones
                ),
            }
        )
        state.status("context:" + symbol.value, now, ctx.model_dump_json())
        state.status(
            "setups:" + symbol.value,
            now,
            json.dumps({"as_of": now.isoformat(), "candidates": [], "rejections": {}}),
        )
        q = c["request"].execution.quote
        q = q.model_copy(
            update={
                "tick": q.tick.model_copy(update={"symbol": symbol}),
                "session": q.session.model_copy(update={"symbol": symbol}),
            }
        )
        state.status("quote:" + symbol.value, now, q.model_dump_json())
        for tf in (Timeframe.D1, Timeframe.H4, Timeframe.H1, Timeframe.M15, Timeframe.M5):
            candles = tuple(
                Candle(
                    time=now - tf.duration * (250 - i),
                    open=100,
                    high=102,
                    low=99,
                    close=101,
                    tick_volume=10,
                    real_volume=None,
                    spread_points=1,
                )
                for i in range(250)
            )
            bars.append(
                BarSeries(
                    symbol=symbol,
                    timeframe=tf,
                    candles=candles,
                    source=c["request"].context.frames[0].source,
                    completeness="COMPLETE",
                    coverage_start=candles[0].time,
                    coverage_end=now,
                )
            )
    snapshot = projection(
        state,
        ops,
        now,
        c["report"].mode,
        c["engine"]().catalog.manifest,
        (c["record"],),
        c["store"].status(c["book"].account.identity.account_ref),
        tuple(bars),
        [
            {
                "at": (now - timedelta(seconds=1)).isoformat(),
                "equity": "10000",
                "balance": "10000",
                "drawdown": "0",
            },
            {"at": now.isoformat(), "equity": "9900", "balance": "10000", "drawdown": ".01"},
        ],
    )
    token = SecretStr("SYNTHETIC_TEST_TOKEN_" + "x" * 32)
    key = SecretStr("SYNTHETIC_SIGNING_KEY_" + "y" * 32)
    config = BridgeConfig(
        snapshot_path=tmp_path / "snapshot.json",
        audit_path=tmp_path / "ai-audit.sqlite3",
        principals=(
            Principal(
                principal_id="test-research",
                token_sha256=hashlib.sha256(token.get_secret_value().encode()).hexdigest(),
                tools=TOOLS,
            ),
        ),
    )
    publish(snapshot, config.snapshot_path, key)
    adapter = ReadOnlyTradingAdapter(config, token, key, lambda: now)
    return {
        "adapter": adapter,
        "snapshot": snapshot,
        "config": config,
        "token": token,
        "key": key,
        "now": now,
        "state": state,
        "ops": ops,
        "risk_case": c,
    }
