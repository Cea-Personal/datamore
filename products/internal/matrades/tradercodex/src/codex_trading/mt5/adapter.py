"""Synchronous, single-owner, read-only adapter to a dedicated local Windows terminal."""

import hashlib
import json
import logging
import math
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from types import TracebackType
from typing import Any

from pydantic import SecretStr, ValidationError

from codex_trading.config import MT5Settings
from codex_trading.logging import LogEvent
from codex_trading.models import Provenance, Quote, Symbol, as_utc
from codex_trading.mt5.backend import READ_OPERATIONS, OfficialMT5Backend, ReadOnlyBackend
from codex_trading.mt5.errors import ErrorKind, MT5Error, classify
from codex_trading.mt5.quality import candle_quality, epoch, raw_digest, record, records
from codex_trading.mt5.schemas import (
    AccountSnapshot,
    AccountTradeMode,
    Availability,
    BrokerIdentity,
    BrokerQuote,
    BrokerTick,
    CandleBatch,
    ConnectionHealth,
    Deal,
    Order,
    Position,
    SessionStatus,
    SymbolMapping,
    Timeframe,
    TradingSpecification,
    require_interval,
)
from codex_trading.mt5.sessions import ScheduleFile, VerifiedSchedule, session_status
from codex_trading.mt5.timebase import BrokerTimeBasis


def utc_now() -> datetime:
    return datetime.now(UTC)


def _native_price(value: Any, digits: int | None) -> Any:
    """Remove only native binary-float noise next to the broker's decimal grid."""
    if (
        digits is None
        or not 0 <= digits <= 15
        or not isinstance(value, float)
        or not math.isfinite(value)
    ):
        return value
    original = Decimal(str(value))
    quantum = Decimal(1).scaleb(-digits)
    try:
        rounded = original.quantize(quantum)
    except InvalidOperation:
        return value
    tolerance = min(Decimal(str(math.ulp(value))) * 2, quantum * Decimal("0.00000001"))
    return rounded if abs(original - rounded) <= tolerance else value


class MT5ReadOnlyAdapter:
    def __init__(
        self,
        settings: MT5Settings,
        backend: ReadOnlyBackend | None = None,
        *,
        clock: Callable[[], datetime] = utc_now,
        sleep: Callable[[float], None] = time.sleep,
        schedules: ScheduleFile | None = None,
    ) -> None:
        self._settings = settings
        self._policy = settings.read_only
        self.broker_time_basis = BrokerTimeBasis(self._policy.broker_time_zone)
        self.__backend = backend
        self._clock = clock
        self._sleep = sleep
        self._connected = False
        self._attached = False
        self._terminal_reachable = False
        self._broker_reachable = False
        self._identity_verified = False
        self._terminal_build: int | None = None
        self._identity: BrokerIdentity | None = None
        self._mappings: dict[Symbol, SymbolMapping] = {}
        if schedules is None and self._policy.schedule_file is not None:
            try:
                schedules = ScheduleFile.model_validate_json(
                    self._policy.schedule_file.read_text(encoding="utf-8"),
                )
            except Exception:
                raise MT5Error(ErrorKind.CONFIGURATION) from None
        self._schedules = schedules or ScheduleFile()
        self._logger = logging.getLogger("codex_trading")

    def _now(self) -> datetime:
        return as_utc(self._clock())

    def _backend(self) -> ReadOnlyBackend:
        if self.__backend is None:
            self.__backend = OfficialMT5Backend()
        return self.__backend

    def _invoke(self, operation: str, *args: Any, **kwargs: Any) -> Any:
        if operation not in READ_OPERATIONS:
            raise MT5Error(ErrorKind.UNSUPPORTED)
        try:
            value = self._backend().call(operation, *args, **kwargs)
        except MT5Error:
            raise
        except Exception:
            raise MT5Error(ErrorKind.REQUEST) from None
        if value is None or value is False:
            try:
                code = self._backend().error_code()
            except Exception:
                raise MT5Error(ErrorKind.REQUEST) from None
            raise MT5Error(classify(code), code)
        return value

    def _verify(self) -> tuple[dict[str, Any], dict[str, Any]]:
        self._terminal_reachable = self._broker_reachable = self._identity_verified = False
        self._terminal_build = None
        terminal = record(self._invoke("terminal_info"))
        self._terminal_reachable = True
        build = terminal.get("build")
        if type(build) is not int or build < 0:
            raise MT5Error(ErrorKind.DATA_QUALITY)
        self._terminal_build = build
        if not terminal.get("connected"):
            raise MT5Error(ErrorKind.CONNECTION)
        self._broker_reachable = True
        account = record(self._invoke("account_info"))
        if (
            self._settings.login is None
            or self._settings.server is None
            or str(account.get("login")) != self._settings.login.get_secret_value()
            or account.get("server") != self._settings.server.get_secret_value()
        ):
            raise MT5Error(ErrorKind.IDENTITY)
        self._identity_verified = True
        return terminal, account

    def _establish(self) -> None:
        if (
            self._settings.terminal_path is None
            or self._settings.login is None
            or (self._settings.server is None)
        ):
            raise MT5Error(ErrorKind.CONFIGURATION)
        # Attach to the configured terminal. No login or account switching; password unused.
        self._attached = True
        self._invoke(
            "initialize",
            str(self._settings.terminal_path),
            timeout=self._policy.initialize_timeout_ms,
        )
        _, account = self._verify()
        try:
            identity = self._broker_identity(account)
        except (KeyError, TypeError, AttributeError, ValidationError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None
        if self._identity and self._identity.account_ref != identity.account_ref:
            raise MT5Error(ErrorKind.IDENTITY)
        self._identity = identity
        self._connected = True
        self._mappings.clear()
        self._logger.info(LogEvent.MT5_CONNECTED)

    @staticmethod
    def _broker_identity(account: dict[str, Any]) -> BrokerIdentity:
        return BrokerIdentity(
            broker=account["company"],
            account_ref=hashlib.sha256(
                json.dumps(
                    [account["server"], str(account["login"])],
                    separators=(",", ":"),
                ).encode()
            ).hexdigest(),
            server_ref=hashlib.sha256(account["server"].encode()).hexdigest(),
            login=SecretStr(str(account["login"])),
            server=SecretStr(account["server"]),
        )

    def calculate_profit(
        self, side: int, broker_symbol: str, volume: Decimal, entry: Decimal, exit: Decimal
    ) -> Decimal:
        return self._calculation("order_calc_profit", side, broker_symbol, volume, entry, exit)

    def calculate_margin(
        self, side: int, broker_symbol: str, volume: Decimal, entry: Decimal
    ) -> Decimal:
        return self._calculation("order_calc_margin", side, broker_symbol, volume, entry)

    def _calculation(
        self, operation: str, side: int, broker_symbol: str, *values: Decimal
    ) -> Decimal:
        if (
            side not in (0, 1)
            or not broker_symbol
            or any(not value.is_finite() or value <= 0 for value in values)
        ):
            raise MT5Error(ErrorKind.DATA_QUALITY)
        result = Decimal(
            str(self._request(operation, side, broker_symbol, *(float(value) for value in values)))
        )
        if not result.is_finite() or (operation == "order_calc_margin" and result < 0):
            raise MT5Error(ErrorKind.DATA_QUALITY)
        return result

    def disconnect(self) -> None:
        self._connected = False
        self._mappings.clear()
        if self.__backend is not None and self._attached:
            try:
                self.__backend.call("shutdown")
            except Exception:
                self._logger.warning(LogEvent.MT5_DISCONNECT_FAILED)
        self._attached = False
        self._logger.info(LogEvent.MT5_DISCONNECTED)

    def _request(self, operation: str, *args: Any, **kwargs: Any) -> Any:
        error = MT5Error(ErrorKind.CONNECTION)
        for attempt in range(self._policy.retry_attempts):
            try:
                if not self._connected:
                    self._establish()
                self._verify()
                result = self._invoke(operation, *args, **kwargs)
                self._verify()  # Reject account switches occurring during the request.
                return result
            except MT5Error as failure:
                error = failure
                self._logger.warning(
                    LogEvent.MT5_REQUEST_FAILED, extra={"error_kind": failure.kind}
                )
                if not self._connected or failure.kind in (
                    ErrorKind.IDENTITY,
                    ErrorKind.CONNECTION,
                    ErrorKind.TIMEOUT,
                ):
                    self.disconnect()
                if not failure.retryable or attempt + 1 == self._policy.retry_attempts:
                    break
                self._logger.info(LogEvent.MT5_RETRY, extra={"error_kind": failure.kind})
                self._sleep(self._policy.retry_delay_seconds)
        raise error from None

    def connect(self) -> ConnectionHealth:
        self._request("terminal_info")
        return self.health()

    def health(self) -> ConnectionHealth:
        self._terminal_reachable = self._broker_reachable = self._identity_verified = False
        self._terminal_build = None
        try:
            terminal = record(self._request("terminal_info"))
            return ConnectionHealth(
                checked_at=self._now(),
                terminal_connected=True,
                broker_connected=True,
                identity_verified=True,
                terminal_build=terminal["build"],
            )
        except MT5Error as error:
            return ConnectionHealth(
                checked_at=self._now(),
                terminal_connected=self._terminal_reachable and error.code is None,
                broker_connected=self._broker_reachable and error.code is None,
                identity_verified=False,
                terminal_build=self._terminal_build,
                error=error.kind.value,
            )

    @property
    def identity(self) -> BrokerIdentity:
        if not self._connected or self._identity is None:
            raise MT5Error(ErrorKind.CONNECTION)
        return self._identity

    def account(self) -> AccountSnapshot:
        data = record(self._request("account_info"))
        try:
            return AccountSnapshot(
                identity=self.identity,
                observed_at=self._now(),
                trade_mode={
                    0: AccountTradeMode.DEMO,
                    1: AccountTradeMode.CONTEST,
                    2: AccountTradeMode.REAL,
                }.get(data["trade_mode"], AccountTradeMode.UNKNOWN),
                currency=data["currency"],
                balance=data["balance"],
                equity=data["equity"],
                free_margin=data["margin_free"],
                used_margin=data["margin"],
                margin_level=data["margin_level"] if data["margin"] > 0 else None,
                leverage=data["leverage"],
                trade_allowed=data["trade_allowed"],
                expert_trading_allowed=data["trade_expert"],
            )
        except (KeyError, ValidationError, TypeError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None

    @staticmethod
    def _compatible(symbol: Symbol, data: dict[str, Any]) -> bool:
        # Base/profit currencies also describe shares and their P&L conversion.
        # They do not establish that an instrument is the requested FX/CFD pair.
        mode = data.get("trade_calc_mode")
        if isinstance(mode, bool) or not isinstance(mode, int) or data.get("custom", False):
            return False
        # Official SYMBOL_CALC_MODE values: FOREX=0, FOREX_NO_LEVERAGE=5,
        # CFD=1, CFDLEVERAGE=4. Futures, exchange shares and bonds are distinct.
        if mode not in ((0, 5) if symbol == Symbol.EURUSD else (0, 1, 4, 5)):
            return False
        name = "".join(
            character for character in str(data.get("name", "")).upper() if character.isalnum()
        )
        aliases = {
            Symbol.EURUSD: ("EURUSD",),
            Symbol.XAUUSD: ("XAUUSD", "GOLD"),
            Symbol.BTCUSD: ("BTCUSD", "XBTUSD", "BITCOIN"),
        }[symbol]
        if not any(alias in name for alias in aliases):
            return False
        if symbol == Symbol.BTCUSD:
            if any(alias in name for alias in ("BTCUSDT", "BTCUSDC", "XBTUSDT", "XBTUSDC")):
                return False
            # The observed daily-expiring contract is a different product.
            if str(data.get("name", "")).upper().endswith(".DAILY"):
                return False
        base = {"GOLD": "XAU", "XBT": "BTC"}.get(
            str(data.get("currency_base", "")).upper(),
            str(data.get("currency_base", "")).upper(),
        )
        if str(data.get("currency_profit", "")).upper() != "USD":
            return False
        if base == symbol.value[:3]:
            return True
        # Observed broker gold and Bitcoin CFDs are denominated in USD.
        # Preserve those labels and require the complete observed product identity.
        profile = {
            Symbol.XAUUSD: ("XAUUSD", "gold (spot)", "metals\\xauusd"),
            Symbol.BTCUSD: ("BTCUSD", "bitcoin", "crypto\\btcusd"),
        }.get(symbol)
        return (
            profile is not None
            and base == "USD"
            and mode == 4
            and data.get("custom") is False
            and str(data.get("currency_margin", "")).upper() == "USD"
            and str(data.get("name", "")).upper() == profile[0]
            and " ".join(str(data.get("description", "")).casefold().split()) == profile[1]
            and str(data.get("path", "")).replace("/", "\\").casefold() == profile[2]
        )

    def symbol_catalog(self, search: str) -> tuple[dict[str, Any], ...]:
        """Show matching catalog metadata, including rejected/unmapped instruments."""
        terms = tuple(term.strip().casefold() for term in search.split(","))
        if not terms or any(not term or len(term) > 64 for term in terms) or len(terms) > 8:
            raise MT5Error(ErrorKind.CONFIGURATION)
        fields = (
            "name",
            "description",
            "path",
            "currency_base",
            "currency_profit",
            "currency_margin",
            "trade_calc_mode",
            "trade_mode",
            "custom",
            "select",
            "trade_contract_size",
            "trade_tick_size",
            "volume_min",
            "volume_max",
            "volume_step",
            "digits",
            "point",
            "trade_tick_value",
            "trade_tick_value_profit",
            "trade_tick_value_loss",
            "swap_mode",
            "swap_long",
            "swap_short",
            "swap_rollover3days",
            "margin_initial",
            "margin_maintenance",
        )
        result = []
        for item in records(self._request("symbols_get")):
            text = " ".join(
                str(item.get(key, "")) for key in ("name", "description", "path")
            ).casefold()
            if any(term in text for term in terms):
                result.append(
                    {
                        **{key: item.get(key) for key in fields},
                        "compatible_instruments": [
                            symbol.value for symbol in Symbol if self._compatible(symbol, item)
                        ],
                    }
                )
        return tuple(result)

    def discover_symbols(self) -> dict[Symbol, tuple[SymbolMapping, ...]]:
        catalog = records(self._request("symbols_get"))
        try:
            if any(
                not isinstance(item.get("name"), str) or not item["name"].strip()
                for item in catalog
            ):
                raise MT5Error(ErrorKind.DATA_QUALITY)
            return {
                symbol: tuple(
                    SymbolMapping(
                        symbol=symbol,
                        broker_symbol=item["name"],
                        base_currency=item["currency_base"],
                        profit_currency=item["currency_profit"],
                    )
                    for item in catalog
                    if self._compatible(symbol, item)
                )
                for symbol in Symbol
            }
        except (KeyError, TypeError, ValidationError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None

    def mapping(self, symbol: Symbol) -> SymbolMapping:
        candidates = self.discover_symbols()[symbol]
        override = self._policy.symbol_overrides.get(symbol)
        selected = [
            item for item in candidates if override is None or item.broker_symbol == override
        ]
        if len(selected) != 1:
            raise MT5Error(ErrorKind.SYMBOL_MAPPING)
        mapping = selected[0]
        info = record(self._request("symbol_info", mapping.broker_symbol))
        if info.get("name") != mapping.broker_symbol or not self._compatible(symbol, info):
            raise MT5Error(ErrorKind.SYMBOL_MAPPING)
        if not info.get("select"):
            self._request("symbol_select", mapping.broker_symbol, True)
        self._mappings[symbol] = mapping
        return mapping

    def specification(self, symbol: Symbol) -> TradingSpecification:
        mapping = self.mapping(symbol)
        info = record(self._request("symbol_info", mapping.broker_symbol))
        if info.get("name") != mapping.broker_symbol or not self._compatible(symbol, info):
            raise MT5Error(ErrorKind.SYMBOL_MAPPING)
        flags = {
            1: "MARKET",
            2: "LIMIT",
            4: "STOP",
            8: "STOP_LIMIT",
            16: "STOP_LOSS",
            32: "TAKE_PROFIT",
            64: "CLOSE_BY",
        }
        try:
            return TradingSpecification(
                identity=self.identity,
                mapping=mapping,
                observed_at=self._now(),
                digits=info["digits"],
                point=info["point"],
                contract_size=info["trade_contract_size"],
                tick_size=info["trade_tick_size"],
                tick_value=info["trade_tick_value"],
                tick_value_profit=info["trade_tick_value_profit"],
                tick_value_loss=info["trade_tick_value_loss"],
                volume_min=info["volume_min"],
                volume_max=info["volume_max"],
                volume_step=info["volume_step"],
                stops_level_points=info["trade_stops_level"],
                freeze_level_points=info["trade_freeze_level"],
                spread_points=info["spread"],
                spread_floating=info["spread_float"],
                trade_mode=info["trade_mode"],
                order_mode_flags=info["order_mode"],
                supported_order_types=tuple(
                    name for bit, name in flags.items() if info["order_mode"] & bit
                ),
                filling_mode_flags=info["filling_mode"],
                expiration_mode_flags=info["expiration_mode"],
            )
        except (KeyError, ValidationError, TypeError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None

    def _schedule(self, mapping: SymbolMapping) -> VerifiedSchedule | None:
        schedule = self._schedules.schedules.get(mapping.symbol)
        if schedule and (
            schedule.broker_symbol != mapping.broker_symbol
            or schedule.server_ref != self.identity.server_ref
        ):
            raise MT5Error(ErrorKind.CONFIGURATION)
        return schedule

    def session(self, symbol: Symbol) -> SessionStatus:
        spec = self.specification(symbol)
        return session_status(symbol, self._now(), self._schedule(spec.mapping), spec.trade_mode)

    def _tick(
        self, row: dict[str, Any], mapping: SymbolMapping, now: datetime, digits: int | None = None
    ) -> BrokerTick:
        try:
            seconds = self.broker_time_basis.epoch(row["time"])
            stamp = (
                self.broker_time_basis.epoch(row["time_msc"], True)
                if row.get("time_msc")
                else seconds
            )
            if abs((stamp - seconds).total_seconds()) >= 1:
                raise MT5Error(ErrorKind.DATA_QUALITY)
            return BrokerTick(
                identity=self.identity,
                symbol=mapping.symbol,
                broker_symbol=mapping.broker_symbol,
                time=stamp,
                received_at=now,
                bid=_native_price(row["bid"], digits),
                ask=_native_price(row["ask"], digits),
                last=_native_price(row["last"], digits),
                volume=row["volume"],
                volume_real=row.get("volume_real"),
                flags=row["flags"],
            )
        except (KeyError, ValidationError, TypeError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None

    def current_quote(self, symbol: Symbol) -> BrokerQuote:
        spec = self.specification(symbol)
        tick = self._tick(
            record(self._request("symbol_info_tick", spec.mapping.broker_symbol)),
            spec.mapping,
            self._now(),
            spec.digits,
        )
        now = self._now()
        age = (now - tick.time).total_seconds()
        if age < -self._policy.clock_tolerance_seconds:
            raise MT5Error(ErrorKind.DATA_QUALITY)
        status = session_status(symbol, now, self._schedule(spec.mapping), spec.trade_mode)
        if status.availability == Availability.CLOSED:
            raise MT5Error(ErrorKind.MARKET_CLOSED)
        if age > self._policy.quote_max_age_seconds:
            raise MT5Error(ErrorKind.STALE_PRICE)
        if tick.bid <= 0 or tick.ask < tick.bid:
            raise MT5Error(ErrorKind.DATA_QUALITY)
        spread = tick.ask - tick.bid
        bps = spread / tick.bid * Decimal(10000)
        limit = self._policy.max_spread_bps.get(symbol)
        if limit is not None and bps > limit:
            raise MT5Error(ErrorKind.DATA_QUALITY)
        return BrokerQuote(
            tick=tick,
            broker_spread_points=spec.spread_points,
            calculated_spread=spread,
            spread_bps=bps,
            session=status,
        )

    def clock_diagnostic(self, symbol: Symbol) -> dict[str, Any]:
        """Inspect timestamps without selecting symbols or providing executable prices."""
        candidates = self.discover_symbols()[symbol]
        override = self._policy.symbol_overrides.get(symbol)
        selected = [
            item for item in candidates if override is None or item.broker_symbol == override
        ]
        output: dict[str, Any] = {
            "symbol": symbol.value,
            "configured_override": override,
            "compatible_candidates": [item.model_dump(mode="json") for item in candidates],
            "clock_tolerance_seconds": self._policy.clock_tolerance_seconds,
            "broker_time_zone": self._policy.broker_time_zone,
            "broker_time_reference": self._policy.broker_time_reference,
            "quote_max_age_seconds": self._policy.quote_max_age_seconds,
            "executable": False,
        }
        if len(selected) != 1:
            return {**output, "status": "SYMBOL_MAPPING_UNRESOLVED"}
        mapping = selected[0]
        info = record(self._request("symbol_info", mapping.broker_symbol))
        if info.get("name") != mapping.broker_symbol or not self._compatible(symbol, info):
            raise MT5Error(ErrorKind.SYMBOL_MAPPING)
        started = self._now()
        data = record(self._request("symbol_info_tick", mapping.broker_symbol))
        observed = self._now()
        try:
            seconds = epoch(data["time"])
            tick_time = epoch(data["time_msc"], True) if data.get("time_msc") else seconds
        except (KeyError, TypeError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None
        normalized = self.broker_time_basis.decode(tick_time)
        age = (observed - normalized).total_seconds()
        if abs((tick_time - seconds).total_seconds()) >= 1:
            status = "INCONSISTENT_TICK_TIMESTAMPS"
        elif observed < started:
            status = "LOCAL_CLOCK_MOVED_BACKWARDS"
        elif age < -self._policy.clock_tolerance_seconds:
            status = "FUTURE_TICK"
        elif age > self._policy.quote_max_age_seconds:
            status = "STALE_TICK"
        else:
            status = "WITHIN_CLOCK_BOUNDS"
        return {
            **output,
            "broker_symbol": mapping.broker_symbol,
            "market_watch_selected": info.get("select") is True,
            "request_started_utc": started.isoformat(),
            "windows_utc": observed.isoformat(),
            "tick_seconds_utc": seconds.isoformat(),
            "tick_utc": tick_time.isoformat(),
            "tick_minus_windows_seconds": (tick_time - observed).total_seconds(),
            "normalized_tick_utc": normalized.isoformat(),
            "normalized_tick_minus_windows_seconds": -age,
            "request_elapsed_seconds": (observed - started).total_seconds(),
            "status": status,
        }

    def quote(self, symbol: Symbol) -> Quote | None:
        """Foundation quote port; unknown session, failed freshness or future ticks fail closed."""
        try:
            value = self.current_quote(symbol)
            if (
                value.session.availability != Availability.OPEN
                or value.tick.time > value.tick.received_at
            ):
                return None
            tick = value.tick
            digest = hashlib.sha256(tick.model_dump_json().encode()).hexdigest()
            source = Provenance(
                provider="MetaTrader5",
                dataset_id=self.identity.account_ref,
                record_id=digest,
                observed_at=tick.time,
                received_at=tick.received_at,
                sha256=digest,
            )
            return Quote(symbol=symbol, bid=tick.bid, ask=tick.ask, source=source)
        except MT5Error:
            return None

    def history(
        self, symbol: Symbol, timeframe: Timeframe, start: datetime, end: datetime
    ) -> CandleBatch:
        start, end = as_utc(start), as_utc(end)
        require_interval(start, end)
        if (
            end > self._now()
            or end - start > timeframe.duration * self._policy.max_bars_per_request
        ):
            raise MT5Error(ErrorKind.CONFIGURATION)
        mapping = self.mapping(symbol)
        broker_start, broker_end = self.broker_time_basis.interval(start, end)
        raw = records(
            self._request(
                "copy_rates_range",
                mapping.broker_symbol,
                self._backend().constant(f"TIMEFRAME_{timeframe.value}"),
                broker_start,
                broker_end - timedelta(microseconds=1),
            )
        )
        now = self._now()
        try:
            digest = raw_digest(raw)
            normalized = [
                {**row, "time": int(self.broker_time_basis.epoch(row["time"]).timestamp())}
                for row in raw
            ]
            candles, complete, missing, excluded, issues = candle_quality(
                normalized,
                timeframe,
                start,
                end,
                now,
                self._schedule(mapping),
                self._policy.bar_anchors.get(timeframe),
                self._policy.max_bars_per_request,
                time_basis=self.broker_time_basis,
            )
        except (KeyError, TypeError, ValueError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None
        return CandleBatch(
            identity=self.identity,
            mapping=mapping,
            timeframe=timeframe,
            requested_start=start,
            requested_end=end,
            collected_at=now,
            candles=candles,
            raw_sha256=digest,
            completeness=complete,
            missing_opens=missing,
            excluded_incomplete=excluded,
            issues=issues,
        )

    def history_policy_digest(self) -> str:
        # Operational retry/quote/tick bounds and file locations do not change candle validity.
        evidence = {
            "quality_version": 1,
            "bar_anchors": {
                timeframe.value: stamp.isoformat()
                for timeframe, stamp in self._policy.bar_anchors.items()
            },
            "schedules": self._schedules.model_dump(mode="json"),
        }
        if self._policy.broker_time_zone != "UTC":
            evidence["broker_time_basis"] = {
                "timezone": self._policy.broker_time_zone,
                "reference": self._policy.broker_time_reference,
            }
        return hashlib.sha256(
            json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    @property
    def max_bars_per_request(self) -> int:
        return self._policy.max_bars_per_request

    def ticks(self, symbol: Symbol, start: datetime, end: datetime) -> tuple[BrokerTick, ...]:
        start, end = as_utc(start), as_utc(end)
        require_interval(start, end)
        if (
            end > self._now()
            or end - start > timedelta(seconds=self._policy.max_tick_interval_seconds)
            or start.microsecond
            or end.microsecond
        ):
            raise MT5Error(ErrorKind.CONFIGURATION)
        mapping = self.mapping(symbol)
        broker_start, broker_end = self.broker_time_basis.interval(start, end)
        rows = records(
            self._request(
                "copy_ticks_range",
                mapping.broker_symbol,
                broker_start,
                broker_end - timedelta(microseconds=1),
                self._backend().constant("COPY_TICKS_ALL"),
            )
        )  # COPY_TICKS_ALL
        if len(rows) > self._policy.max_ticks_per_request:
            raise MT5Error(ErrorKind.DATA_QUALITY)
        now = self._now()
        result = tuple(self._tick(row, mapping, now) for row in rows)
        previous: datetime | None = None
        for tick in result:
            if (
                not start <= tick.time < end
                or tick.time > now
                or (previous is not None and tick.time < previous)
                or (tick.bid > 0 and tick.ask > 0 and tick.ask < tick.bid)
            ):
                raise MT5Error(ErrorKind.DATA_QUALITY)
            previous = tick.time
        return result

    def _canonical(self, broker_symbol: str) -> Symbol | None:
        # Never discard positions in other markets; an unmapped instrument remains explicit.
        return next(
            (
                symbol
                for symbol, mapping in self._mappings.items()
                if mapping.broker_symbol == broker_symbol
            ),
            None,
        )

    def positions(self) -> tuple[Position, ...]:
        output = []
        try:
            for row in records(self._request("positions_get")):
                output.append(
                    Position(
                        identity=self.identity,
                        observed_at=self._now(),
                        ticket=row["ticket"],
                        identifier=row["identifier"],
                        broker_symbol=row["symbol"],
                        symbol=self._canonical(row["symbol"]),
                        side=row["type"],
                        opened_at=self.broker_time_basis.epoch(row["time_msc"], True),
                        updated_at=self.broker_time_basis.epoch(row["time_update_msc"], True),
                        volume=row["volume"],
                        price_open=row["price_open"],
                        price_current=row["price_current"],
                        stop_loss=row["sl"] or None,
                        take_profit=row["tp"] or None,
                        profit=row["profit"],
                        swap=row["swap"],
                        magic=row["magic"],
                        comment=row.get("comment", ""),
                    )
                )
        except (KeyError, ValidationError, TypeError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None
        return tuple(output)

    def _orders(self, operation: str, *args: Any) -> tuple[Order, ...]:
        output = []
        try:
            for row in records(self._request(operation, *args)):
                output.append(
                    Order(
                        identity=self.identity,
                        observed_at=self._now(),
                        ticket=row["ticket"],
                        broker_symbol=row["symbol"],
                        symbol=self._canonical(row["symbol"]),
                        order_type=row["type"],
                        state=row["state"],
                        setup_at=self.broker_time_basis.epoch(row["time_setup_msc"], True),
                        done_at=self.broker_time_basis.epoch(row["time_done_msc"], True)
                        if row["time_done_msc"]
                        else None,
                        expires_at=self.broker_time_basis.epoch(row["time_expiration"])
                        if row["time_expiration"]
                        else None,
                        volume_initial=row["volume_initial"],
                        volume_current=row["volume_current"],
                        price_open=row["price_open"],
                        price_current=row["price_current"],
                        stop_loss=row["sl"] or None,
                        take_profit=row["tp"] or None,
                        position_id=row["position_id"],
                        magic=row["magic"],
                        comment=row.get("comment", ""),
                    )
                )
        except (KeyError, ValidationError, TypeError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None
        return tuple(output)

    def pending_orders(self) -> tuple[Order, ...]:
        return self._orders("orders_get")

    def historical_orders(self, start: datetime, end: datetime) -> tuple[Order, ...]:
        start, end = as_utc(start), as_utc(end)
        require_interval(start, end)
        broker_start, broker_end = self.broker_time_basis.interval(start, end)
        return self._orders(
            "history_orders_get", broker_start, broker_end - timedelta(microseconds=1)
        )

    def historical_deals(self, start: datetime, end: datetime) -> tuple[Deal, ...]:
        start, end = as_utc(start), as_utc(end)
        require_interval(start, end)
        broker_start, broker_end = self.broker_time_basis.interval(start, end)
        output = []
        try:
            for row in records(
                self._request(
                    "history_deals_get", broker_start, broker_end - timedelta(microseconds=1)
                )
            ):
                output.append(
                    Deal(
                        identity=self.identity,
                        observed_at=self._now(),
                        ticket=row["ticket"],
                        order_ticket=row["order"],
                        position_id=row["position_id"],
                        broker_symbol=row["symbol"],
                        symbol=self._canonical(row["symbol"]),
                        deal_type=row["type"],
                        entry=row["entry"],
                        time=self.broker_time_basis.epoch(row["time_msc"], True),
                        volume=row["volume"],
                        price=row["price"],
                        profit=row["profit"],
                        commission=row["commission"],
                        swap=row["swap"],
                        fee=row["fee"],
                        magic=row["magic"],
                        comment=row.get("comment", ""),
                    )
                )
        except (KeyError, ValidationError, TypeError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None
        return tuple(output)

    def __enter__(self) -> "MT5ReadOnlyAdapter":
        try:
            self.connect()
        except Exception:
            self.disconnect()
            raise
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.disconnect()
