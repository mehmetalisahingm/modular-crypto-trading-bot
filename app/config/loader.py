from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from app.config.settings import AppConfig, EnvironmentSettings
from app.models import AppMode


@dataclass(slots=True)
class LoadedConfig:
    app: AppConfig
    env: EnvironmentSettings
    source_path: Path


def load_config(path: str | Path) -> LoadedConfig:
    source_path = Path(path).resolve()
    raw_data = _read_config_file(source_path)
    app_config = AppConfig.model_validate(raw_data).resolve_paths(source_path.parent)
    env = EnvironmentSettings()
    _validate_live_trading(app_config=app_config, env=env)
    return LoadedConfig(app=app_config, env=env, source_path=source_path)


def _read_config_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    if path.suffix.lower() in {".yaml", ".yml"}:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if path.suffix.lower() == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    raise ValueError("Unsupported config format. Use YAML or JSON.")


def _validate_live_trading(app_config: AppConfig, env: EnvironmentSettings) -> None:
    if app_config.mode != AppMode.LIVE:
        return
    if not app_config.live_trading_enabled:
        raise ValueError("Live mode requires live_trading_enabled=true in config.")
    if not env.enable_live_trading:
        raise ValueError("Live mode requires ENABLE_LIVE_TRADING=true in the environment.")
    if not env.exchange_api_key or not env.exchange_api_secret:
        raise ValueError("Live mode requires exchange API credentials.")
    if app_config.exchange.passphrase_required and not env.exchange_api_password:
        raise ValueError("Live mode requires EXCHANGE_API_PASSWORD for this exchange.")


def dump_config(config: AppConfig) -> str:
    return json.dumps(config.model_dump(mode="json"), indent=2)

