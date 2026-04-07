from __future__ import annotations

from datetime import timezone

import pandas as pd
from pydantic import BaseModel, Field

from app.models import Signal, SignalAction, StrategyContext
from app.plugins.base import PluginMetadata, StrategyPlugin


class BreakoutParameters(BaseModel):
    lookback_period: int = Field(default=20, ge=3)
    breakout_buffer_pct: float = Field(default=0.001, ge=0.0, le=0.1)
    signal_confidence: float = Field(default=0.7, ge=0.0, le=1.0)


class BreakoutStrategy(StrategyPlugin):
    metadata = PluginMetadata(
        name="breakout",
        version="1.0.0",
        description="Range breakout strategy that trades continuation through recent highs and lows.",
        tags=["breakout", "momentum"],
    )
    parameters_model = BreakoutParameters

    def generate_signal(self, symbol: str, candles: pd.DataFrame, context: StrategyContext) -> Signal:
        lookback = self.parameters["lookback_period"]
        if len(candles) < lookback + 1:
            return Signal(
                symbol=symbol,
                action=SignalAction.HOLD,
                timestamp=candles.iloc[-1]["timestamp"].to_pydatetime(),
                reason="Not enough bars for breakout window",
            )

        dataframe = candles.copy()
        last_bar = dataframe.iloc[-1]
        recent = dataframe.iloc[-lookback - 1 : -1]
        breakout_high = float(recent["high"].max())
        breakout_low = float(recent["low"].min())
        close_price = float(last_bar["close"])
        buffer_pct = self.parameters["breakout_buffer_pct"]
        upper_trigger = breakout_high * (1 + buffer_pct)
        lower_trigger = breakout_low * (1 - buffer_pct)
        action = SignalAction.HOLD
        reason = "Price remains inside breakout range"

        if close_price > upper_trigger:
            action = SignalAction.BUY
            reason = "Close broke above recent range high"
        elif close_price < lower_trigger:
            action = SignalAction.SELL
            reason = "Close broke below recent range low"

        return Signal(
            symbol=symbol,
            action=action,
            timestamp=last_bar["timestamp"].to_pydatetime().astimezone(timezone.utc),
            confidence=self.parameters["signal_confidence"],
            reason=reason,
            metadata={
                "breakout_high": breakout_high,
                "breakout_low": breakout_low,
            },
            stop_loss=breakout_low if action == SignalAction.BUY else breakout_high if action == SignalAction.SELL else None,
        )

