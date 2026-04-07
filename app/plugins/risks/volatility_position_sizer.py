from __future__ import annotations

from pydantic import BaseModel, Field

from app.indicators.technical import atr
from app.models import OrderRequest, RiskContext, RiskDecision, RiskDecisionStatus, Signal
from app.plugins.base import PluginMetadata, RiskPlugin


class VolatilityPositionSizerParameters(BaseModel):
    atr_period: int = Field(default=14, ge=3)
    risk_multiplier: float = Field(default=1.0, gt=0.0, le=5.0)
    min_fraction: float = Field(default=0.05, gt=0.0, le=1.0)
    max_fraction: float = Field(default=0.35, gt=0.0, le=1.0)


class VolatilityPositionSizer(RiskPlugin):
    metadata = PluginMetadata(
        name="volatility_position_sizer",
        version="1.0.0",
        description="Scales order size down when ATR-based volatility rises.",
        tags=["position-sizing", "volatility", "atr"],
    )
    parameters_model = VolatilityPositionSizerParameters

    def evaluate(self, order: OrderRequest, signal: Signal, context: RiskContext) -> RiskDecision:
        candles = context.candles
        if candles is None or len(candles) < self.parameters["atr_period"] + 1:
            return RiskDecision(status=RiskDecisionStatus.APPROVE, reason="Not enough data for ATR sizing", order=order)

        atr_series = atr(candles, self.parameters["atr_period"])
        last_atr = float(atr_series.iloc[-1])
        if not last_atr or context.current_price <= 0:
            return RiskDecision(status=RiskDecisionStatus.APPROVE, reason="ATR unavailable", order=order)

        volatility_pct = (last_atr / context.current_price) * self.parameters["risk_multiplier"]
        capital_fraction = max(
            self.parameters["min_fraction"],
            min(self.parameters["max_fraction"], 1 / (1 + max(volatility_pct, 0))),
        )
        target_quantity = (context.portfolio.cash * capital_fraction) / context.current_price
        if target_quantity <= 0:
            return RiskDecision(status=RiskDecisionStatus.REJECT, reason="ATR sizing yielded zero quantity")

        new_quantity = min(order.quantity, round(target_quantity, 8)) if order.quantity > 0 else round(target_quantity, 8)
        updated_order = order.model_copy(update={"quantity": new_quantity})
        decision = RiskDecisionStatus.MODIFY if round(new_quantity, 8) != round(order.quantity, 8) else RiskDecisionStatus.APPROVE
        reason = "Order size adjusted by ATR volatility" if decision == RiskDecisionStatus.MODIFY else "ATR sizing approved"
        return RiskDecision(status=decision, reason=reason, order=updated_order)

