from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class AppMode(str, Enum):
    DRY_RUN = "dry_run"
    BACKTEST = "backtest"
    LIVE = "live"


class SignalAction(str, Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
    CLOSE = "close"


class OrderSide(str, Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"


class OrderStatus(str, Enum):
    NEW = "new"
    SUBMITTED = "submitted"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class PositionSide(str, Enum):
    LONG = "long"
    SHORT = "short"


class RiskDecisionStatus(str, Enum):
    APPROVE = "approve"
    MODIFY = "modify"
    REJECT = "reject"


class Candle(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


class Tick(BaseModel):
    timestamp: datetime
    symbol: str
    price: float
    bid: float | None = None
    ask: float | None = None
    volume: float | None = None


class Signal(BaseModel):
    model_config = ConfigDict(extra="allow")

    signal_id: str = Field(default_factory=lambda: str(uuid4()))
    symbol: str
    action: SignalAction
    timestamp: datetime
    confidence: float = 0.0
    reason: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    stop_loss: float | None = None
    take_profit: float | None = None
    quantity_hint: float | None = None


class OrderRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    client_order_id: str = Field(default_factory=lambda: str(uuid4()))
    symbol: str
    side: OrderSide
    quantity: float
    order_type: OrderType = OrderType.MARKET
    price: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    strategy_name: str
    reason: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class Fill(BaseModel):
    fill_id: str = Field(default_factory=lambda: str(uuid4()))
    order_id: str
    symbol: str
    side: OrderSide
    quantity: float
    price: float
    fee: float = 0.0
    timestamp: datetime


class Position(BaseModel):
    symbol: str
    side: PositionSide
    quantity: float
    average_entry: float
    current_price: float = 0.0
    stop_loss: float | None = None
    take_profit: float | None = None
    opened_at: datetime
    updated_at: datetime
    realized_pnl: float = 0.0

    @property
    def is_open(self) -> bool:
        return self.quantity > 0

    @property
    def unrealized_pnl(self) -> float:
        direction = 1 if self.side == PositionSide.LONG else -1
        return (self.current_price - self.average_entry) * self.quantity * direction


class Trade(BaseModel):
    trade_id: str = Field(default_factory=lambda: str(uuid4()))
    symbol: str
    side: PositionSide
    quantity: float
    entry_price: float
    exit_price: float
    realized_pnl: float
    opened_at: datetime
    closed_at: datetime
    strategy_name: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class PortfolioSnapshot(BaseModel):
    timestamp: datetime
    cash: float
    realized_pnl: float
    unrealized_pnl: float
    total_equity: float
    asset_balances: dict[str, float] = Field(default_factory=dict)
    positions: dict[str, Position] = Field(default_factory=dict)


class StrategyContext(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    symbol: str
    timeframe: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    mode: AppMode
    portfolio: PortfolioSnapshot
    current_position: Position | None = None
    extras: dict[str, Any] = Field(default_factory=dict)


class RiskContext(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    timestamp: datetime
    portfolio: PortfolioSnapshot
    current_position: Position | None = None
    daily_pnl: float = 0.0
    open_positions: int = 0
    current_price: float = 0.0
    candles: Any | None = None
    starting_balance: float = 0.0
    trades_today: int = 0
    extras: dict[str, Any] = Field(default_factory=dict)


class RiskDecision(BaseModel):
    status: RiskDecisionStatus
    reason: str = ""
    order: OrderRequest | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class PluginDescriptor(BaseModel):
    name: str
    version: str
    description: str
    plugin_type: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class BacktestResult(BaseModel):
    strategy_name: str
    symbol: str
    timeframe: str
    starting_balance: float
    final_equity: float
    total_return_pct: float
    net_profit: float
    win_rate: float
    max_drawdown_pct: float
    sharpe_ratio: float
    trade_count: int
    average_win: float
    average_loss: float
    profit_factor: float
    equity_curve: list[float] = Field(default_factory=list)
    trades: list[Trade] = Field(default_factory=list)
    metrics: dict[str, float] = Field(default_factory=dict)


class PerformanceSummary(BaseModel):
    total_trades: int
    realized_pnl: float
    win_rate: float
    open_positions: int
    latest_equity: float | None = None
    latest_run_mode: str | None = None

