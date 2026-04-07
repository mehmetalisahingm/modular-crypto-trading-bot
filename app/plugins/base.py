from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar

import pandas as pd
from pydantic import BaseModel, Field

from app.models import OrderRequest, RiskContext, RiskDecision, Signal, StrategyContext


class EmptyParameters(BaseModel):
    """Default empty parameter model for plugins."""


class PluginMetadata(BaseModel):
    name: str
    version: str
    description: str
    author: str = "solo-dev"
    tags: list[str] = Field(default_factory=list)


class StrategyPlugin(ABC):
    plugin_type: ClassVar[str] = "strategy"
    metadata: ClassVar[PluginMetadata]
    parameters_model: ClassVar[type[BaseModel]] = EmptyParameters

    def __init__(self, parameters: dict[str, Any] | None = None):
        parsed = self.parameters_model(**(parameters or {}))
        self.parameters = parsed.model_dump()
        self.on_init()

    def on_init(self) -> None:
        """Called after plugin parameters are validated."""

    def on_start(self) -> None:
        """Called when the engine session starts."""

    def on_tick(self, symbol: str, tick: Any, context: StrategyContext) -> Signal | None:
        return None

    def on_bar(self, symbol: str, candles: pd.DataFrame, context: StrategyContext) -> Signal:
        return self.generate_signal(symbol=symbol, candles=candles, context=context)

    @abstractmethod
    def generate_signal(self, symbol: str, candles: pd.DataFrame, context: StrategyContext) -> Signal:
        """Generate the next standardized signal from market data."""

    def on_order_filled(self, order: OrderRequest) -> None:
        """Called when an order associated with the strategy fills."""

    def on_stop(self) -> None:
        """Called when the strategy is stopped."""

    def on_shutdown(self) -> None:
        """Called when the engine is shutting down."""


class RiskPlugin(ABC):
    plugin_type: ClassVar[str] = "risk"
    metadata: ClassVar[PluginMetadata]
    parameters_model: ClassVar[type[BaseModel]] = EmptyParameters

    def __init__(self, parameters: dict[str, Any] | None = None):
        parsed = self.parameters_model(**(parameters or {}))
        self.parameters = parsed.model_dump()

    @abstractmethod
    def evaluate(
        self,
        order: OrderRequest,
        signal: Signal,
        context: RiskContext,
    ) -> RiskDecision:
        """Approve, modify, or reject an order proposal."""

