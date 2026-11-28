import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import SecretStr

from codex_trading.operations.backup import backup, restore, retain, verify
from codex_trading.operations.lock import ProcessLock
from codex_trading.operations.monitoring import REQUIRED_HEALTH, AlertKind, OperationsStore
from codex_trading.operations.supervisor import RestartBudget
from codex_trading.operations.telegram import TelegramDelivery


def test_worker_crash_restart_budget(now):
    budget = RestartBudget(limit=2)
    assert budget.failed(now) == 2
    assert budget.failed(now) == 4
    assert budget.failed(now) is None
    assert budget.failed(now + timedelta(minutes=11)) == 2


def test_process_lock_prevents_duplicates_and_releases_after_exit(tmp_path):
    with (
        ProcessLock("account-test", tmp_path),
        pytest.raises(RuntimeError),
        ProcessLock("account-test", tmp_path),
    ):
        pytest.fail("duplicate lock acquired")
    with ProcessLock("account-test", tmp_path):
        pass


def test_missing_and_stale_health_is_unknown(tmp_path, now):
    store = OperationsStore(tmp_path / "ops.sqlite3")
    assert len(store.observations(now)) == len(REQUIRED_HEALTH)
    assert all(r.status == "UNKNOWN" for r in store.observations(now))
    store.health("worker", "OK", "CYCLE_COMPLETE", now, ttl=10)
    assert next(r for r in store.observations(now) if r.component == "worker").status == "OK"
    assert (
        next(
            r for r in store.observations(now + timedelta(seconds=11)) if r.component == "worker"
        ).status
        == "UNKNOWN"
    )


def test_notification_failure_retry_and_redaction(tmp_path, now):
    store = OperationsStore(tmp_path / "ops.sqlite3")
    store.alert("id", AlertKind.LOCKOUT, now)
    store.alert("id", AlertKind.LOCKOUT, now)
    messages = []

    def sender(token, chat, message):
        messages.append(message)
        return len(messages) > 1

    delivery = TelegramDelivery(
        store, SecretStr("SECRET_TOKEN"), SecretStr("SECRET_CHAT"), True, sender
    )
    assert delivery.deliver(now) == 0
    assert delivery.deliver(now) == 0 and len(messages) == 1
    assert delivery.deliver(now + timedelta(seconds=31)) == 1
    assert delivery.deliver(now + timedelta(seconds=60)) == 0
    assert all("SECRET" not in m and "account" not in m for m in messages)
    with store.connect() as db:
        assert db.execute("SELECT count(*) FROM alerts").fetchone()[0] == 1
        assert "SECRET" not in str(db.execute("SELECT * FROM operations_audit").fetchall())


def test_notifications_disabled_by_default(tmp_path, now):
    store = OperationsStore(tmp_path / "ops.sqlite3")
    store.alert("id", AlertKind.STARTED, now)
    delivery = TelegramDelivery(
        store,
        SecretStr("TOKEN"),
        SecretStr("CHAT"),
        sender=lambda *_: pytest.fail("network delivery forbidden"),
    )
    assert delivery.deliver(now) == 0


def test_online_wal_backup_and_fail_closed_restore(tmp_path, now):
    root = tmp_path / "runtime"
    root.mkdir()
    db = sqlite3.connect(root / "journal.sqlite3")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE trades(id INTEGER)")
    db.execute("INSERT INTO trades VALUES(7)")
    db.commit()
    (root / "prices.parquet").write_bytes(b"SYNTHETIC_IMMUTABLE_HISTORY")
    (root / ".env").write_text("SECRET")
    saved = backup(root, tmp_path / "backups", now)
    assert len(verify(saved)) == 2
    restored = tmp_path / "restored"
    restore(saved, restored)
    assert (restored / "EMERGENCY_DISABLE").exists() and not (restored / ".env").exists()
    with closing(sqlite3.connect(restored / "journal.sqlite3")) as recovered:
        assert recovered.execute("SELECT id FROM trades").fetchone()[0] == 7
    db.close()
    with pytest.raises(ValueError):
        restore(saved, restored)
    assert retain(tmp_path / "backups", now + timedelta(days=31)) == 1


@pytest.mark.parametrize("problem", ["corrupt", "traversal", "absolute", "symlink"])
def test_corrupt_backup_rejected(tmp_path, now, problem):
    root = tmp_path / "data"
    root.mkdir()
    (root / "test.json").write_text("{}")
    saved = backup(root, tmp_path / "backups", now)
    manifest = saved / "backup-manifest.json"
    data = json.loads(manifest.read_text())
    if problem == "corrupt":
        (saved / "test.json").write_text("CORRUPTED")
    elif problem == "symlink":
        (saved / "test.json").unlink()
        (saved / "test.json").symlink_to(root / "test.json")
    else:
        data["files"] = {
            "../outside.json"
            if problem == "traversal"
            else str((saved / "test.json").resolve()): "a" * 64
        }
        manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        verify(saved)


def test_backup_destination_cannot_recurse(tmp_path, now):
    with pytest.raises(ValueError):
        backup(tmp_path, tmp_path / "backups", now)


def test_continuous_equity_observation_and_restart_history_gap(risk_case):
    c = risk_case
    risk = c["risk_engine"]()
    risk.observe(c["book"], c["now"])
    changed = c["book"].model_copy(
        update={"account": c["book"].account.model_copy(update={"equity": Decimal(9300)})}
    )
    risk.observe(changed, c["now"])
    assert c["store"].status(c["book"].account.identity.account_ref).lockout
    with pytest.raises(ValueError):
        risk.observe(
            c["book"].model_copy(update={"history_start": c["now"] + timedelta(days=1)}), c["now"]
        )


def test_delayed_withdrawal_history_does_not_create_false_drawdown(risk_case):
    from codex_trading.mt5.schemas import Deal

    c = risk_case
    engine = c["risk_engine"]()
    engine.observe(c["book"], c["now"])
    stamp = c["now"] + timedelta(seconds=1)
    account = c["book"].account.model_copy(
        update={"balance": Decimal(9000), "equity": Decimal(9000), "observed_at": stamp}
    )
    incomplete = c["book"].model_copy(update={"account": account, "observed_at": stamp})
    with pytest.raises(ValueError):
        engine.observe(incomplete, stamp)
    assert c["store"].status(account.identity.account_ref).peak_equity == Decimal(10000)
    assert c["store"].status(account.identity.account_ref).lockout is None
    deal = Deal(
        identity=account.identity,
        observed_at=stamp,
        ticket=99,
        order_ticket=0,
        position_id=0,
        broker_symbol="",
        symbol=None,
        deal_type=2,
        entry=0,
        time=stamp,
        volume=0,
        price=0,
        profit=-1000,
        commission=0,
        swap=0,
        fee=0,
        magic=0,
    )
    engine.observe(incomplete.model_copy(update={"deals": (deal,)}), stamp)
    assert c["store"].status(account.identity.account_ref).peak_equity == Decimal(9000)
    assert c["store"].status(account.identity.account_ref).lockout is None
