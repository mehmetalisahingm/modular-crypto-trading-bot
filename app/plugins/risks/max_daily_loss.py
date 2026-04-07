from __future__ import annotations

from pydantic import BaseModel, Field

from app.models import OrderRequest, RiskContext, RiskDecision, RiskDecisionStatus, Signal
from app.plugins.base import PluginMetadata, RiskPlugin


class MaxDailyLossParameters(BaseModel):
    max_daily_loss_pct: float = Field(default=0.03, gt=0.0, le=0.5)


class MaxDailyLossGuard(RiskPlugin):
    metadata = PluginMetadata(
        name="max_daily_loss",
        version="1.0.0",
        description="Blocks new orders once the session breaches a configured daily loss threshold.",
        tags=["guard", "drawdown"],
    )
    parameters_model = MaxDailyLossParameters

    def evaluate(self, order: OrderRequest, signal: Signal, context: RiskContext) -> RiskDecision:
        threshold = -context.starting_balance * self.parameters["max_daily_loss_pct"]
        if context.daily_pnl <= threshold:
            return RiskDecision(
                status=RiskDecisionStatus.REJECT,
                reason=f"Daily PnL {context.daily_pnl:.2f} breached guardrail {threshold:.2f}",
            )
        return RiskDecision(status=RiskDecisionStatus.APPROVE, reason="Daily loss within threshold", order=order)

