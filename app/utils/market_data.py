from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.models import Candle


def load_ohlcv_csv(path: str | Path) -> pd.DataFrame:
    dataframe = pd.read_csv(path)
    if "timestamp" not in dataframe.columns:
        raise ValueError("CSV must contain a timestamp column")
    dataframe["timestamp"] = pd.to_datetime(dataframe["timestamp"], utc=True)
    required = {"open", "high", "low", "close", "volume"}
    missing = required.difference(dataframe.columns)
    if missing:
        raise ValueError(f"CSV is missing OHLCV columns: {sorted(missing)}")
    dataframe = dataframe.sort_values("timestamp").reset_index(drop=True)
    return dataframe


def candles_from_dataframe(dataframe: pd.DataFrame) -> list[Candle]:
    return [
        Candle(
            timestamp=row.timestamp.to_pydatetime(),
            open=float(row.open),
            high=float(row.high),
            low=float(row.low),
            close=float(row.close),
            volume=float(row.volume),
        )
        for row in dataframe.itertuples(index=False)
    ]

