from __future__ import annotations

from pydantic import BaseModel, Field

from app.models import OrderRequest, RiskContext, RiskDecision, RiskDecisionStatus, Signal
from app.plugins.base import PluginMetadata, RiskPlugin


class FixedFractionalParameters(BaseModel):
    risk_pct: float = Field(default=0.01, gt=0.0, le=0.1)
    min_notional: float = Field(default=50.0, ge=0.0)
    default_stop_loss_pct: float = Field(default=0.02, gt=0.0, le=0.2)


class FixedFractionalRiskManager(RiskPlugin):
    metadata = PluginMetadata(
        name="fixed_fractional",
        version="1.0.0",
        description="Sizes each trade so max capital at risk is capped by a fixed percentage.",
        tags=["position-sizing", "capital-preservation"],
    )
    parameters_model = FixedFractionalParameters

    def evaluate(self, order: OrderRequest, signal: Signal, context: RiskContext) -> RiskDecision:
        price = context.current_price or order.price or 0.0
        if price <= 0:
            return RiskDecision(status=RiskDecisionStatus.REJECT, reason="Cannot size order without a valid price")

        risk_capital = context.portfolio.cash * self.parameters["risk_pct"]
        stop_loss = order.stop_loss or signal.stop_loss
        if stop_loss:
            unit_risk = abs(price - stop_loss)
        else:
            unit_risk = price * self.parameters["default_stop_loss_pct"]

        if unit_risk <= 0:
            return RiskDecision(status=RiskDecisionStatus.REJECT, reason="Invalid unit risk calculated")

        target_quantity = risk_capital / unit_risk
        if order.side.value == "buy":
            max_affordable = context.portfolio.cash / price
            target_quantity = min(target_quantity, max_affordable)

        min_qty = self.parameters["min_notional"] / price if self.parameters["min_notional"] else 0.0
        target_quantity = max(target_quantity, min_qty)

        if target_quantity <= 0:
            return RiskDecision(status=RiskDecisionStatus.REJECT, reason="Calculated quantity is not tradeable")

        updated_order = order.model_copy(update={"quantity": round(target_quantity, 8)})
        decision = RiskDecisionStatus.MODIFY if round(order.quantity, 8) != round(target_quantity, 8) else RiskDecisionStatus.APPROVE
        reason = "Order size adjusted using fixed fractional risk" if decision == RiskDecisionStatus.MODIFY else "Order approved"
        return RiskDecision(status=decision, reason=reason, order=updated_order)

