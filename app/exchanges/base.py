from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.models import Candle, OrderRequest


class BaseExchange(ABC):
    @abstractmethod
    def fetch_ohlcv(self, symbol: str, timeframe: str, limit: int = 200) -> list[Candle]:
        """Fetch normalized OHLCV candles."""

    @abstractmethod
    def fetch_ticker(self, symbol: str) -> dict[str, Any]:
        """Fetch a normalized ticker payload."""

    @abstractmethod
    def fetch_order_book(self, symbol: str) -> dict[str, Any]:
        """Fetch a normalized order book payload."""

    @abstractmethod
    def create_order(self, order: OrderRequest) -> dict[str, Any]:
        """Create an order using the underlying venue."""

    @abstractmethod
    def cancel_order(self, order_id: str, symbol: str) -> dict[str, Any]:
        """Cancel an existing order."""

    @abstractmethod
    def fetch_balance(self) -> dict[str, Any]:
        """Fetch a normalized balance payload."""

    @abstractmethod
    def fetch_positions(self) -> list[dict[str, Any]]:
        """Fetch current exchange-side positions where supported."""

    @abstractmethod
    def normalize_symbol(self, symbol: str) -> str:
        """Normalize user-facing symbols into venue format."""

