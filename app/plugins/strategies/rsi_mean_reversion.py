from __future__ import annotations

from datetime import timezone

import pandas as pd
from pydantic import BaseModel, Field

from app.indicators.technical import rsi
from app.models import Signal, SignalAction, StrategyContext
from app.plugins.base import PluginMetadata, StrategyPlugin


class RSIMeanReversionParameters(BaseModel):
    rsi_period: int = Field(default=14, ge=2)
    oversold: float = Field(default=30.0, ge=1.0, le=50.0)
    overbought: float = Field(default=70.0, ge=50.0, le=99.0)
    signal_confidence: float = Field(default=0.68, ge=0.0, le=1.0)


class RSIMeanReversionStrategy(StrategyPlugin):
    metadata = PluginMetadata(
        name="rsi_mean_reversion",
        version="1.0.0",
        description="Mean reversion strategy using RSI oversold and overbought thresholds.",
        tags=["rsi", "mean-reversion"],
    )
    parameters_model = RSIMeanReversionParameters

    def generate_signal(self, symbol: str, candles: pd.DataFrame, context: StrategyContext) -> Signal:
        period = self.parameters["rsi_period"]
        if len(candles) < period + 2:
            return Signal(
                symbol=symbol,
                action=SignalAction.HOLD,
                timestamp=candles.iloc[-1]["timestamp"].to_pydatetime(),
                reason="Not enough bars for RSI",
            )

        dataframe = candles.copy()
        dataframe["rsi"] = rsi(dataframe["close"], period)
        last_bar = dataframe.iloc[-1]
        rsi_value = float(last_bar["rsi"])
        action = SignalAction.HOLD
        reason = "RSI inside neutral band"
        stop_loss = None
        take_profit = None

        if rsi_value <= self.parameters["oversold"]:
            action = SignalAction.BUY
            reason = f"RSI {rsi_value:.2f} below oversold threshold"
            stop_loss = float(dataframe["low"].tail(5).min())
            take_profit = float(dataframe["close"].tail(10).mean())
        elif rsi_value >= self.parameters["overbought"]:
            action = SignalAction.SELL
            reason = f"RSI {rsi_value:.2f} above overbought threshold"
            stop_loss = float(dataframe["high"].tail(5).max())
            take_profit = float(dataframe["close"].tail(10).mean())

        return Signal(
            symbol=symbol,
            action=action,
            timestamp=last_bar["timestamp"].to_pydatetime().astimezone(timezone.utc),
            confidence=self.parameters["signal_confidence"],
            reason=reason,
            metadata={"rsi": rsi_value},
            stop_loss=stop_loss,
            take_profit=take_profit,
        )

