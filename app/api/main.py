from __future__ import annotations

import os

from fastapi import FastAPI

from app.plugins.discovery import list_risk_descriptors, list_strategy_descriptors
from app.services.session_manager import SessionController

DEFAULT_CONFIG_PATH = os.getenv("BOT_CONFIG_PATH", "configs/dry_run.yaml")
controller = SessionController(default_config_path=DEFAULT_CONFIG_PATH)

app = FastAPI(title="Modular Crypto Trading Bot", version="0.1.0")


def _positions_payload():
    return [
        {
            "symbol": row.symbol,
            "side": row.side,
            "quantity": row.quantity,
            "average_entry": row.average_entry,
            "current_price": row.current_price,
            "stop_loss": row.stop_loss,
            "take_profit": row.take_profit,
            "realized_pnl": row.realized_pnl,
            "unrealized_pnl": row.unrealized_pnl,
            "opened_at": row.opened_at.isoformat() if row.opened_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
        for row in controller.context.repository.list_positions()
    ]


def _recent_trades_payload(limit: int = 20):
    return [
        {
            "trade_id": row.trade_id,
            "symbol": row.symbol,
            "side": row.side,
            "quantity": row.quantity,
            "entry_price": row.entry_price,
            "exit_price": row.exit_price,
            "realized_pnl": row.realized_pnl,
            "strategy_name": row.strategy_name,
            "opened_at": row.opened_at.isoformat() if row.opened_at else None,
            "closed_at": row.closed_at.isoformat() if row.closed_at else None,
        }
        for row in controller.context.repository.list_recent_trades(limit=limit)
    ]


@app.get("/health")
def health():
    context = controller.context
    return {
        "status": "ok",
        "mode": context.loaded_config.app.mode.value,
        "session_running": controller.is_running(),
        "database_url": context.loaded_config.app.database_url,
    }


@app.get("/strategies")
def strategies():
    return [item.model_dump() for item in list_strategy_descriptors()]


@app.get("/risk-plugins")
def risk_plugins():
    return [item.model_dump() for item in list_risk_descriptors()]


@app.get("/positions")
def positions():
    return _positions_payload()


@app.get("/trades/recent")
def trades_recent(limit: int = 20):
    return _recent_trades_payload(limit=limit)


@app.get("/performance/summary")
def performance_summary():
    return controller.context.repository.get_performance_summary().model_dump()


@app.get("/runs")
def runs(limit: int = 20):
    return controller.context.repository.list_runs(limit=limit)


@app.post("/session/start")
def session_start(iterations: int | None = None, config_path: str | None = None):
    return controller.start(config_path=config_path, iterations=iterations)


@app.post("/session/stop")
def session_stop():
    return controller.stop()
