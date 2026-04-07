from __future__ import annotations

from datetime import timezone

import pandas as pd
from pydantic import BaseModel, Field, model_validator

from app.indicators.technical import ema
from app.models import Signal, SignalAction, StrategyContext
from app.plugins.base import PluginMetadata, StrategyPlugin


class EMACrossoverParameters(BaseModel):
    fast_period: int = Field(default=5, ge=2)
    slow_period: int = Field(default=12, ge=3)
    signal_confidence: float = Field(default=0.75, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_periods(self) -> "EMACrossoverParameters":
        if self.fast_period >= self.slow_period:
            raise ValueError("fast_period must be smaller than slow_period")
        return self


class EMACrossoverStrategy(StrategyPlugin):
    metadata = PluginMetadata(
        name="ema_crossover",
        version="1.0.0",
        description="Trend-following EMA crossover strategy with standardized buy/sell signals.",
        tags=["trend", "ema", "crossover"],
    )
    parameters_model = EMACrossoverParameters

    def generate_signal(self, symbol: str, candles: pd.DataFrame, context: StrategyContext) -> Signal:
        slow_period = self.parameters["slow_period"]
        fast_period = self.parameters["fast_period"]
        if len(candles) < slow_period + 2:
            return Signal(
                symbol=symbol,
                action=SignalAction.HOLD,
                timestamp=candles.iloc[-1]["timestamp"].to_pydatetime(),
                reason="Not enough bars for EMA crossover",
            )

        dataframe = candles.copy()
        dataframe["fast_ema"] = ema(dataframe["close"], fast_period)
        dataframe["slow_ema"] = ema(dataframe["close"], slow_period)
        prev_bar = dataframe.iloc[-2]
        last_bar = dataframe.iloc[-1]

        crossed_up = prev_bar["fast_ema"] <= prev_bar["slow_ema"] and last_bar["fast_ema"] > last_bar["slow_ema"]
        crossed_down = prev_bar["fast_ema"] >= prev_bar["slow_ema"] and last_bar["fast_ema"] < last_bar["slow_ema"]

        action = SignalAction.HOLD
        reason = "EMA trend still unchanged"
        stop_loss = None

        if crossed_up:
            action = SignalAction.BUY
            reason = f"Fast EMA crossed above slow EMA ({fast_period}>{slow_period})"
            stop_loss = float(dataframe["low"].tail(5).min())
        elif crossed_down:
            action = SignalAction.SELL
            reason = f"Fast EMA crossed below slow EMA ({fast_period}<{slow_period})"
            stop_loss = float(dataframe["high"].tail(5).max())

        return Signal(
            symbol=symbol,
            action=action,
            timestamp=last_bar["timestamp"].to_pydatetime().astimezone(timezone.utc),
            confidence=self.parameters["signal_confidence"],
            reason=reason,
            metadata={
                "fast_ema": float(last_bar["fast_ema"]),
                "slow_ema": float(last_bar["slow_ema"]),
            },
            stop_loss=stop_loss,
        )

