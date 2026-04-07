from __future__ import annotations

from datetime import datetime, timezone
import logging
import time
from typing import Any

import ccxt

from app.exchanges.base import BaseExchange
from app.models import Candle, OrderRequest


class CCXTExchange(BaseExchange):
    def __init__(
        self,
        exchange_name: str,
        api_key: str | None = None,
        api_secret: str | None = None,
        password: str | None = None,
        sandbox: bool = True,
        live_enabled: bool = False,
        rate_limit_ms: int = 1000,
        logger: logging.Logger | None = None,
    ) -> None:
        exchange_cls = getattr(ccxt, exchange_name)
        self.client = exchange_cls(
            {
                "apiKey": api_key,
                "secret": api_secret,
                "password": password,
                "enableRateLimit": True,
                "rateLimit": rate_limit_ms,
            }
        )
        self.client.set_sandbox_mode(sandbox)
        self.client.load_markets()
        self.live_enabled = live_enabled
        self.logger = logger or logging.getLogger("trading_bot")

    def _call_with_retry(self, method_name: str, *args: Any, retries: int = 3, **kwargs: Any) -> Any:
        last_error: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                method = getattr(self.client, method_name)
                return method(*args, **kwargs)
            except Exception as exc:  # pragma: no cover - depends on exchange/network
                last_error = exc
                self.logger.warning(
                    "Exchange call failed",
                    extra={"event": "exchange_retry", "context": {"method": method_name, "attempt": attempt}},
                )
                time.sleep(0.25 * attempt)
        raise RuntimeError(f"Exchange call failed after retries: {method_name}") from last_error

    def fetch_ohlcv(self, symbol: str, timeframe: str, limit: int = 200) -> list[Candle]:
        normalized_symbol = self.normalize_symbol(symbol)
        rows = self._call_with_retry("fetch_ohlcv", normalized_symbol, timeframe=timeframe, limit=limit)
        return [
            Candle(
                timestamp=datetime.fromtimestamp(row[0] / 1000, tz=timezone.utc),
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[5]),
            )
            for row in rows
        ]

    def fetch_ticker(self, symbol: str) -> dict[str, Any]:
        return self._call_with_retry("fetch_ticker", self.normalize_symbol(symbol))

    def fetch_order_book(self, symbol: str) -> dict[str, Any]:
        return self._call_with_retry("fetch_order_book", self.normalize_symbol(symbol))

    def create_order(self, order: OrderRequest) -> dict[str, Any]:
        if not self.live_enabled:
            raise RuntimeError("CCXT live order creation is disabled by safety guard")
        symbol = self.normalize_symbol(order.symbol)
        quantity = self._format_quantity(symbol, order.quantity)
        return self._call_with_retry(
            "create_order",
            symbol,
            order.order_type.value,
            order.side.value,
            quantity,
            order.price,
            order.metadata,
        )

    def cancel_order(self, order_id: str, symbol: str) -> dict[str, Any]:
        return self._call_with_retry("cancel_order", order_id, self.normalize_symbol(symbol))

    def fetch_balance(self) -> dict[str, Any]:
        return self._call_with_retry("fetch_balance")

    def fetch_positions(self) -> list[dict[str, Any]]:
        if hasattr(self.client, "fetch_positions"):
            return self._call_with_retry("fetch_positions")
        return []

    def normalize_symbol(self, symbol: str) -> str:
        normalized = symbol.upper().replace("-", "/")
        if normalized not in self.client.markets:
            raise ValueError(f"Unsupported symbol for exchange: {normalized}")
        return normalized

    def _format_quantity(self, symbol: str, quantity: float) -> float:
        market = self.client.markets[symbol]
        min_qty = market.get("limits", {}).get("amount", {}).get("min") or 0
        if quantity < min_qty:
            raise ValueError(f"Order quantity {quantity} below minimum lot size {min_qty}")
        return float(self.client.amount_to_precision(symbol, quantity))
