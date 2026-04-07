from __future__ import annotations

from pydantic import BaseModel, Field

from app.models import OrderRequest, RiskContext, RiskDecision, RiskDecisionStatus, Signal
from app.plugins.base import PluginMetadata, RiskPlugin


class MaxConcurrentPositionsParameters(BaseModel):
    max_positions: int = Field(default=3, ge=1)


class MaxConcurrentPositionsGuard(RiskPlugin):
    metadata = PluginMetadata(
        name="max_concurrent_positions",
        version="1.0.0",
        description="Prevents the engine from opening more positions than the configured cap.",
        tags=["guard", "exposure"],
    )
    parameters_model = MaxConcurrentPositionsParameters

    def evaluate(self, order: OrderRequest, signal: Signal, context: RiskContext) -> RiskDecision:
        if context.current_position is not None:
            return RiskDecision(status=RiskDecisionStatus.APPROVE, reason="Position update allowed", order=order)
        if context.open_positions >= self.parameters["max_positions"]:
            return RiskDecision(
                status=RiskDecisionStatus.REJECT,
                reason=f"Open positions limit reached ({self.parameters['max_positions']})",
            )
        return RiskDecision(status=RiskDecisionStatus.APPROVE, reason="Position count within limit", order=order)

