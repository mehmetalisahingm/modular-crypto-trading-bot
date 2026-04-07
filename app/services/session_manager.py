from __future__ import annotations

from pathlib import Path
from threading import Event, Thread

from app.models import AppMode
from app.services.bootstrap import AppContext, build_context
from app.engine.trading_engine import TradingEngine


class SessionController:
    def __init__(self, default_config_path: str) -> None:
        self.default_config_path = str(Path(default_config_path).resolve())
        self._context: AppContext | None = None
        self._engine: TradingEngine | None = None
        self._thread: Thread | None = None
        self._stop_event: Event | None = None

    def load_context(self, config_path: str | None = None) -> AppContext:
        self._context = build_context(config_path or self.default_config_path)
        return self._context

    @property
    def context(self) -> AppContext:
        if self._context is None:
            return self.load_context()
        return self._context

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, config_path: str | None = None, iterations: int | None = None) -> dict:
        if self.is_running():
            return {"status": "already_running"}
        context = self.load_context(config_path)
        if context.loaded_config.app.mode == AppMode.BACKTEST:
            raise ValueError("API session start expects dry_run or live mode, not backtest")
        self._stop_event = Event()
        self._engine = TradingEngine(
            config=context.loaded_config,
            exchange=context.exchange,
            repository=context.repository,
            strategies=context.strategies,
            risk_plugins=context.risk_plugins,
            logger=context.logger,
        )
        self._thread = Thread(
            target=self._engine.run,
            kwargs={"iterations": iterations, "stop_event": self._stop_event},
            daemon=True,
        )
        self._thread.start()
        return {"status": "started", "mode": context.loaded_config.app.mode.value}

    def stop(self) -> dict:
        if not self.is_running():
            return {"status": "not_running"}
        assert self._stop_event is not None
        self._stop_event.set()
        assert self._thread is not None
        self._thread.join(timeout=5)
        self._thread = None
        self._engine = None
        self._stop_event = None
        return {"status": "stopped"}
