from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from app.exchanges.base import BaseExchange
from app.models import Candle, OrderRequest
from app.utils.market_data import candles_from_dataframe, load_ohlcv_csv


class MockExchange(BaseExchange):
    def __init__(self, csv_path: str | None = None, starting_balance: float = 10000.0) -> None:
        self.starting_balance = starting_balance
        self.current_index = 1
        self.dataframe = self._load_dataframe(csv_path)

    def _load_dataframe(self, csv_path: str | None) -> pd.DataFrame:
        if csv_path:
            return load_ohlcv_csv(csv_path)
        return pd.DataFrame(
            [
                {
                    "timestamp": pd.Timestamp.utcnow(),
                    "open": 30000.0,
                    "high": 30100.0,
                    "low": 29900.0,
                    "close": 30050.0,
                    "volume": 10.0,
                }
            ]
        )

    def fetch_ohlcv(self, symbol: str, timeframe: str, limit: int = 200) -> list[Candle]:
        end_index = max(self.current_index, 1)
        frame = self.dataframe.iloc[:end_index].tail(limit)
        return candles_from_dataframe(frame)

    def fetch_ticker(self, symbol: str) -> dict[str, Any]:
        row = self.dataframe.iloc[self.current_index - 1]
        return {
            "symbol": self.normalize_symbol(symbol),
            "last": float(row["close"]),
            "bid": float(row["close"]) * 0.999,
            "ask": float(row["close"]) * 1.001,
            "timestamp": row["timestamp"].isoformat(),
        }

    def fetch_order_book(self, symbol: str) -> dict[str, Any]:
        ticker = self.fetch_ticker(symbol)
        return {
            "symbol": ticker["symbol"],
            "bids": [[ticker["bid"], 1.0]],
            "asks": [[ticker["ask"], 1.0]],
            "timestamp": ticker["timestamp"],
        }

    def create_order(self, order: OrderRequest) -> dict[str, Any]:
        ticker = self.fetch_ticker(order.symbol)
        return {
            "id": order.client_order_id,
            "symbol": self.normalize_symbol(order.symbol),
            "side": order.side.value,
            "type": order.order_type.value,
            "status": "closed",
            "price": ticker["last"],
            "amount": order.quantity,
        }

    def cancel_order(self, order_id: str, symbol: str) -> dict[str, Any]:
        return {"id": order_id, "symbol": self.normalize_symbol(symbol), "status": "canceled"}

    def fetch_balance(self) -> dict[str, Any]:
        return {"total": {"USDT": self.starting_balance}}

    def fetch_positions(self) -> list[dict[str, Any]]:
        return []

    def normalize_symbol(self, symbol: str) -> str:
        return symbol.upper().replace("-", "/")

    def advance(self) -> bool:
        if self.current_index < len(self.dataframe):
            self.current_index += 1
            return True
        return False

    def reset(self) -> None:
        self.current_index = 1

