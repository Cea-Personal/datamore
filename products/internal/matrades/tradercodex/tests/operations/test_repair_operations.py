from datetime import timedelta

import pytest
from pydantic import SecretStr

from codex_trading.models import Symbol
from codex_trading.operations.monitoring import AlertKind, OperationsStore, SetupAlert
from codex_trading.operations.sidecar import ReadProcess
from codex_trading.operations.telegram import TelegramDelivery


def test_source_crash_restart_is_bounded_and_does_not_clear_persistent_state(
    tmp_path, now, monkeypatch
):
    ops = OperationsStore(tmp_path / "ops.sqlite3")
    time, processes = [now], []

    class Child:
        def poll(self):
            return 1

        def wait(self, timeout):
            return 1

    def launch(*_a, **_kw):
        processes.append(Child())
        return processes[-1]

    monkeypatch.setattr("codex_trading.operations.sidecar.subprocess.Popen", launch)
    process = ReadProcess(
        "public_sources", ["SYNTHETIC_READ_ONLY"], tmp_path / "stop", ops, lambda: time[0]
    )
    for _ in range(8):
        process.tick()
        time[0] += timedelta(seconds=60)
        process.tick()
    assert len(processes) == 6
    observation = {o.component: o for o in ops.observations(time[0])}["public_sources"]
    assert observation.reason == "RESTART_BUDGET_EXHAUSTED"
    replacement = ReadProcess(
        "public_sources", ["SYNTHETIC_READ_ONLY"], tmp_path / "stop", ops, lambda: time[0]
    )
    replacement.tick()
    assert len(processes) == 6


def test_qualified_notification_has_useful_allowlisted_details_and_deduplicates(tmp_path, now):
    ops = OperationsStore(tmp_path / "ops.sqlite3")
    details = SetupAlert(
        strategy_id="trend-pullback",
        version="1.0.0",
        direction="BULLISH",
        entry=1.1,
        stop=1.09,
        target=1.12,
        expires_at=now + timedelta(seconds=3),
        evidence_ref="a" * 64,
    )
    for _ in range(2):
        ops.alert("signal", AlertKind.QUALIFIED, now, Symbol.EURUSD, details=details)
    sent = []
    delivery = TelegramDelivery(
        ops,
        SecretStr("SYNTHETIC_SECRET"),
        SecretStr("SYNTHETIC_CHAT"),
        enabled=True,
        sender=lambda _token, _chat, msg: sent.append(msg) or True,
    )
    assert delivery.deliver(now) == 1 and delivery.deliver(now) == 0
    assert "BULLISH" in sent[0] and "SL 1.09" in sent[0] and "trend-pullback@1.0.0" in sent[0]
    assert "SYNTHETIC_SECRET" not in sent[0] and "SYNTHETIC_CHAT" not in sent[0]


def test_expired_setup_notification_is_not_delivered_as_a_current_opportunity(tmp_path, now):
    ops = OperationsStore(tmp_path / "ops.sqlite3")
    details = SetupAlert(
        strategy_id="trend-pullback",
        version="1.0.0",
        direction="BULLISH",
        entry=1.1,
        stop=1.09,
        target=1.12,
        expires_at=now + timedelta(seconds=1),
        evidence_ref="a" * 64,
    )
    ops.alert("signal", AlertKind.QUALIFIED, now, Symbol.EURUSD, details=details)
    delivery = TelegramDelivery(
        ops,
        SecretStr("secret"),
        SecretStr("chat"),
        enabled=True,
        sender=lambda *_: pytest.fail("expired setup must not be presented as current"),
    )
    assert delivery.deliver(now + timedelta(seconds=2)) == 0


def test_details_cannot_include_unrestricted_text():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        SetupAlert(
            strategy_id="secret token",
            version="1.0.0",
            direction="BULLISH",
            entry=1,
            stop=0.9,
            target=1.2,
            expires_at="2026-01-01T00:00:00Z",
            evidence_ref="a" * 64,
        )
