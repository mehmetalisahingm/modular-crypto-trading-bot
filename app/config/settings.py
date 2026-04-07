from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.models import AppMode


class EnvironmentSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    exchange_api_key: str | None = Field(default=None, alias="EXCHANGE_API_KEY")
    exchange_api_secret: str | None = Field(default=None, alias="EXCHANGE_API_SECRET")
    exchange_api_password: str | None = Field(default=None, alias="EXCHANGE_API_PASSWORD")
    enable_live_trading: bool = Field(default=False, alias="ENABLE_LIVE_TRADING")


class LoggingConfig(BaseModel):
    level: str = "INFO"


class APIConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8000


class ExchangeConfig(BaseModel):
    name: str = "mock"
    sandbox: bool = True
    rate_limit_ms: int = 1000
    market_data_csv: str | None = "data/sample_btcusdt_1h.csv"
    passphrase_required: bool = False


class RuntimeConfig(BaseModel):
    symbols: list[str] = Field(default_factory=lambda: ["BTC/USDT"])
    timeframe: str = "1h"
    lookback_bars: int = 120
    poll_interval_sec: int = 5
    cooldown_minutes: int = 15
    duplicate_signal_window_sec: int = 60
    max_trades_per_day: int = 20
    max_position_notional: float = 5000.0

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("At least one symbol is required")
        return [item.upper().replace("-", "/") for item in value]


class PortfolioConfig(BaseModel):
    starting_cash: float = 10000.0
    base_currency: str = "USDT"
    fee_rate: float = 0.001
    slippage_bps: float = 5.0
    allow_short: bool = False


class StrategyInstanceConfig(BaseModel):
    plugin: str
    enabled: bool = True
    parameters: dict[str, Any] = Field(default_factory=dict)


class RiskModuleConfig(BaseModel):
    plugin: str
    enabled: bool = True
    parameters: dict[str, Any] = Field(default_factory=dict)


class BacktestConfig(BaseModel):
    csv_path: str = "data/sample_btcusdt_1h.csv"
    starting_balance: float = 10000.0
    fee_rate: float = 0.001
    slippage_bps: float = 5.0
    symbol: str = "BTC/USDT"
    timeframe: str = "1h"


class AppConfig(BaseModel):
    mode: AppMode = AppMode.DRY_RUN
    database_url: str = "sqlite:///./trading_bot.db"
    live_trading_enabled: bool = False
    live_trading_env_var: str = "ENABLE_LIVE_TRADING"
    exchange: ExchangeConfig = Field(default_factory=ExchangeConfig)
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    portfolio: PortfolioConfig = Field(default_factory=PortfolioConfig)
    backtest: BacktestConfig = Field(default_factory=BacktestConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    strategies: list[StrategyInstanceConfig] = Field(default_factory=list)
    risk_modules: list[RiskModuleConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def ensure_safe_defaults(self) -> "AppConfig":
        if self.mode != AppMode.LIVE:
            self.live_trading_enabled = False
        return self

    def resolve_paths(self, base_dir: Path) -> "AppConfig":
        if self.exchange.market_data_csv:
            self.exchange.market_data_csv = _resolve_path(base_dir, self.exchange.market_data_csv)
        self.backtest.csv_path = _resolve_path(base_dir, self.backtest.csv_path)
        return self


def _resolve_path(base_dir: Path, raw_path: str) -> str:
    path = Path(raw_path)
    if path.is_absolute():
        return str(path)
    candidate = (base_dir / path).resolve()
    if candidate.exists():
        return str(candidate)
    project_candidate = (base_dir.parent / path).resolve()
    return str(project_candidate)
