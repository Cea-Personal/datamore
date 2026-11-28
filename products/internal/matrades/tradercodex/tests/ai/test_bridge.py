import hashlib
import io
import json
from datetime import timedelta

import pytest
from pydantic import SecretStr

from codex_trading.ai.adapter import ReadOnlyTradingAdapter
from codex_trading.ai.models import MARKET_TOOLS, TOOLS, BridgeConfig, Principal
from codex_trading.ai.server import MCPServer
from codex_trading.ai.snapshot import publish
from codex_trading.ai.workflows import (
    WorkflowSchedule,
    build_report,
    performance_review,
    write_report,
)


@pytest.mark.parametrize("tool", TOOLS)
def test_all_thirteen_read_tools(bridge_case, tool):
    args = {"symbol": "EURUSD"} if tool in MARKET_TOOLS else {}
    result = bridge_case["adapter"].call(tool, args)
    assert result["status"] == "AVAILABLE", result
    assert result["execution_permission"] is False
    assert result["provenance"] and result["as_of"]


def test_authentication_and_scoped_permissions(bridge_case):
    c = bridge_case
    with pytest.raises(PermissionError):
        ReadOnlyTradingAdapter(c["config"], SecretStr("wrong" * 20), c["key"], lambda: c["now"])
    principal = Principal(
        principal_id="market-only",
        token_sha256=hashlib.sha256(c["token"].get_secret_value().encode()).hexdigest(),
        tools=("get_market_regime",),
    )
    adapter = ReadOnlyTradingAdapter(
        c["config"].model_copy(update={"principals": (principal,)}),
        c["token"],
        c["key"],
        lambda: c["now"],
    )
    assert adapter.tool_names() == ("get_market_regime",)
    assert adapter.call("get_account_risk", {})["reason"] == "TOOL_NOT_PERMITTED"


@pytest.mark.parametrize(
    "tool,args",
    [
        ("order_send", {}),
        ("enable_live", {}),
        ("unlock", {}),
        ("get_market_data", {"symbol": "OTHER"}),
        ("get_market_data", {"symbol": "EURUSD", "path": ".env"}),
        ("get_trade_history", {"sql": "DELETE FROM trades"}),
        ("get_market_regime", {"symbol": "EURUSD", "limit": 501}),
        ("get_market_regime", {"symbol": "EURUSD", "limit": True}),
        ("get_market_regime", {}),
        ("get_account_risk", {"symbol": "EURUSD"}),
    ],
)
def test_forbidden_tools_and_inputs(bridge_case, tool, args):
    result = bridge_case["adapter"].call(tool, args)
    assert result["status"] == "UNAVAILABLE" and result["data"] is None


@pytest.mark.parametrize("failure", ["missing", "tampered", "stale", "future", "short_key"])
def test_untrusted_or_unavailable_snapshot(bridge_case, failure):
    c = bridge_case
    if failure == "missing":
        c["config"].snapshot_path.unlink()
    elif failure == "tampered":
        raw = json.loads(c["config"].snapshot_path.read_text())
        raw["snapshot"]["datasets"][0]["data"]["executable"] = True
        c["config"].snapshot_path.write_text(json.dumps(raw))
    elif failure == "short_key":
        c["adapter"].signing_key = SecretStr("short")
    else:
        c["adapter"].clock = lambda: c["now"] + timedelta(seconds=61 if failure == "stale" else -1)
    result = c["adapter"].call("get_system_health", {})
    assert result["status"] == "UNAVAILABLE"


def test_dataset_freshness_not_replaced_by_snapshot_timestamp(bridge_case):
    c = bridge_case
    snapshot = c["snapshot"].model_copy(
        update={
            "generated_at": c["now"] + timedelta(seconds=10),
            "valid_until": c["now"] + timedelta(seconds=60),
        }
    )
    publish(snapshot, c["config"].snapshot_path, c["key"])
    c["adapter"].clock = lambda: c["now"] + timedelta(seconds=10)
    assert (
        c["adapter"].call("get_market_data", {"symbol": "EURUSD"})["reason"]
        == "DATASET_STALE_OR_FUTURE"
    )


def test_rate_limit_survives_adapter_restart(bridge_case):
    c = bridge_case
    config = c["config"].model_copy(update={"requests_per_minute": 10})
    for _ in range(10):
        ReadOnlyTradingAdapter(config, c["token"], c["key"], lambda: c["now"]).call(
            "get_system_health", {}
        )
    assert (
        c["adapter"]
        .__class__(config, c["token"], c["key"], lambda: c["now"])
        .call("get_system_health", {})["reason"]
        == "RATE_LIMITED"
    )
    with c["adapter"].database() as db:
        rows = db.execute("SELECT * FROM read_access").fetchall()
        assert len(rows) == 11 and c["token"].get_secret_value() not in str(rows)


def test_mcp_protocol_and_no_write_capability(bridge_case):
    server = MCPServer(bridge_case["adapter"])
    assert "error" in server.handle({"jsonrpc": "2.0", "id": 0, "method": "tools/list"})
    result = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-06-18"},
        }
    )
    assert result["result"]["capabilities"] == {"tools": {"listChanged": False}}
    tools = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert {t["name"] for t in tools} == set(TOOLS)
    assert all(t["annotations"]["readOnlyHint"] for t in tools)
    result = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "order_send", "arguments": {}},
        }
    )
    assert result["result"]["isError"]
    output = io.StringIO()
    server.serve(
        io.StringIO(
            "INVALID\n[]\n" + json.dumps({"jsonrpc": "2.0", "id": 5, "method": "ping"}) + "\n"
        ),
        output,
    )
    messages = [json.loads(line) for line in output.getvalue().splitlines()]
    assert len(messages) == 3 and messages[-1]["result"] == {}


def test_oversized_mcp_input_rejected(bridge_case):
    output = io.StringIO()
    MCPServer(bridge_case["adapter"]).serve(io.StringIO("x" * 40000 + "\n"), output)
    assert json.loads(output.getvalue())["error"]["code"] == -32700


@pytest.mark.parametrize(
    "workflow",
    [
        "daily-market-intelligence",
        "london-session-preparation",
        "new-york-session-preparation",
        "daily-trading-portfolio-review",
        "weekly-strategy-research",
    ],
)
def test_each_workflow_produces_reports_without_execution(bridge_case, tmp_path, workflow):
    c = bridge_case
    report = build_report(c["adapter"], workflow, c["now"])
    assert report.status == "COMPLETE", report.missing_information
    assert (
        report.execution_permission is False
        and report.outcome_probability == "PROBABILITY_NOT_ESTABLISHED"
    )
    output = write_report(report, tmp_path / "reports")
    assert (output / "report.json").exists() and (output / "report.md").exists()
    if workflow in {
        "daily-market-intelligence",
        "london-session-preparation",
        "new-york-session-preparation",
    }:
        assert len(list(output.glob("*.svg"))) == 15
    else:
        assert (output / "equity.svg").exists() and (output / "drawdown.svg").exists()


@pytest.mark.parametrize("failure", ["missing", "stale", "conflict"])
def test_workflow_fails_safely(bridge_case, failure):
    c = bridge_case
    if failure == "missing":
        c["config"].snapshot_path.unlink()
    elif failure == "stale":
        c["adapter"].clock = lambda: c["now"] + timedelta(minutes=2)
    else:
        data = list(c["snapshot"].datasets)
        idx = next(
            i
            for i, d in enumerate(data)
            if d.tool == "get_market_context" and d.symbol.value == "EURUSD"
        )
        item = data[idx]
        ctx = dict(item.data)
        ctx["higher_timeframe_direction"] = "BEARISH"
        data[idx] = item.model_copy(update={"data": ctx})
        publish(
            c["snapshot"].model_copy(update={"datasets": tuple(data)}),
            c["config"].snapshot_path,
            c["key"],
        )
    result = build_report(c["adapter"], "daily-market-intelligence", c["now"])
    assert result.status in {"BLOCKED", "PARTIAL"} and result.missing_information


def test_daylight_saving_schedules(now):
    from datetime import UTC, datetime

    job = WorkflowSchedule(
        workflow_id="new-york-session-preparation",
        timezone="America/New_York",
        hour=8,
        minute=0,
        weekdays=(0, 1, 2, 3, 4),
        skills=("technical-analysis",),
        prompt_file="workflows/new-york-session-preparation.md",
    )
    assert job.next_run(datetime(2026, 3, 6, 14, tzinfo=UTC)).hour == 12
    assert job.next_run(datetime(2026, 10, 30, 14, tzinfo=UTC)).hour == 13
    assert job.next_run(datetime(2026, 1, 5, 0, tzinfo=UTC)).hour == 13
    assert job.due_key(datetime(2026, 1, 5, 12, tzinfo=UTC)) is None
    london = job.model_copy(
        update={"workflow_id": "london-session-preparation", "timezone": "Europe/London", "hour": 7}
    )
    assert london.next_run(datetime(2026, 3, 6, 14, tzinfo=UTC)).hour == 7
    assert london.next_run(datetime(2026, 4, 6, 0, tzinfo=UTC)).hour == 6


def test_variable_partial_exit_performance():
    deals = [
        dict(
            position_id=1,
            deal_type=0,
            entry=entry,
            volume=volume,
            profit=profit,
            commission=-1,
            swap=0,
            fee=0,
            time=f"2026-01-05T12:0{i}:00Z",
        )
        for i, (entry, volume, profit) in enumerate([(0, 1, 0), (1, 0.4, 5), (1, 0.6, -2)])
    ]
    result = performance_review({"broker_deals": deals}, [])
    assert result["sample_size"] == 1 and result["net_expectancy"] == 0
    assert result["risk_adjusted_returns"] is None and result["missed_opportunity_profit"] is None
    assert performance_review({"broker_deals": deals[:-1]}, [])["sample_size"] == 0


def test_no_unauthorized_default_configuration(tmp_path):
    config = BridgeConfig(snapshot_path=tmp_path / "missing", audit_path=tmp_path / "audit")
    with pytest.raises(PermissionError):
        ReadOnlyTradingAdapter(config, SecretStr("x" * 64), SecretStr("y" * 64), lambda: None)


def test_advertised_scopes_match_audited_argument_gate(bridge_case):
    server = MCPServer(bridge_case["adapter"])
    server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    tools = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    for tool in tools:
        props = tool["inputSchema"]["properties"]
        assert ("symbol" in props) == (tool["name"] in MARKET_TOOLS)
        assert ("timeframe" in props) == (tool["name"] == "get_market_data")
        assert tool["inputSchema"]["additionalProperties"] is False
