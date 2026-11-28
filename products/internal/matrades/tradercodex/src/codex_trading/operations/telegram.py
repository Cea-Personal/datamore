"""Redacted allowlisted notifications; delivery failure cannot control trading gates."""

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import SecretStr

from codex_trading.operations.monitoring import AlertKind, OperationsStore, SetupAlert


def post_telegram(token: str, chat: str, message: str) -> bool:
    # Never log this token-bearing URL, response body, exception or Request object.
    try:
        request = urllib.request.Request(
            "https://api.telegram.org/bot" + token + "/sendMessage",
            data=urllib.parse.urlencode(
                {"chat_id": chat, "text": message, "protect_content": "true"}
            ).encode(),
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            payload = json.loads(response.read(16384))
            return bool(payload.get("ok") is True)
    except Exception:
        return False


class TelegramDelivery:
    def __init__(
        self,
        store: OperationsStore,
        token: SecretStr | None,
        chat: SecretStr | None,
        enabled: bool = False,
        sender: Callable[[str, str, str], bool] = post_telegram,
    ) -> None:
        self.store, self.token, self.chat, self.enabled, self.sender = (
            store,
            token,
            chat,
            enabled,
            sender,
        )

    def deliver(self, now: datetime) -> int:
        if not self.enabled or not self.token or not self.chat:
            return 0
        # Claim with BEGIN IMMEDIATE so worker/supervisor cannot send the same event concurrently.
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT id,kind,symbol,created,attempts,details FROM alerts "
                "WHERE delivered=0 AND attempts<10 AND next_attempt<=? ORDER BY created LIMIT 1",
                (now.isoformat(),),
            ).fetchone()
            if not row:
                return 0
            identifier, kind, symbol, created, attempts, details = row
            AlertKind(kind)
            from codex_trading.models import Symbol

            if symbol:
                Symbol(symbol)
            created = datetime.fromisoformat(created).isoformat()
            message = (
                f"Codex Trading | {kind}" + (f" | {symbol}" if symbol else "") + f" | {created}"
            )
            if details:
                setup = SetupAlert.model_validate_json(details)
                message += (
                    f"\n{setup.strategy_id}@{setup.version} | {setup.direction}"
                    f"\nEntry {setup.entry:g} | SL {setup.stop:g} | TP {setup.target:g}"
                    f"\nExpires {setup.expires_at.isoformat()}"
                    f"\nEvidence {setup.evidence_ref[:12]} | execution remains gated"
                )
                if now >= setup.expires_at:
                    db.execute("UPDATE alerts SET delivered=-1 WHERE id=?", (identifier,))
                    return 0
            try:
                success = self.sender(
                    self.token.get_secret_value(), self.chat.get_secret_value(), message
                )
            except Exception:
                success = False
            retry = now + timedelta(seconds=min(3600, 30 * 2**attempts))
            db.execute(
                "UPDATE alerts SET attempts=attempts+1,delivered=?,next_attempt=? WHERE id=?",
                (int(success), retry.isoformat(), identifier),
            )
            db.execute(
                "INSERT INTO operations_audit(at,kind,payload) VALUES(?,?,?)",
                (
                    now.isoformat(),
                    "NOTIFICATION_DELIVERED" if success else "NOTIFICATION_FAILED",
                    identifier,
                ),
            )
            return int(success)
