from __future__ import annotations

import importlib
import inspect
import pkgutil
from functools import lru_cache
from typing import TypeVar

from app.models import PluginDescriptor
from app.plugins.base import RiskPlugin, StrategyPlugin

PluginT = TypeVar("PluginT", StrategyPlugin, RiskPlugin)


def _walk_subclasses(base_cls: type[PluginT]) -> set[type[PluginT]]:
    found: set[type[PluginT]] = set()
    for subclass in base_cls.__subclasses__():
        found.add(subclass)
        found.update(_walk_subclasses(subclass))
    return found


def _import_package_modules(package_name: str) -> None:
    package = importlib.import_module(package_name)
    if not hasattr(package, "__path__"):
        return
    for module_info in pkgutil.iter_modules(package.__path__, f"{package_name}."):
        importlib.import_module(module_info.name)


def _discover(package_name: str, base_cls: type[PluginT]) -> dict[str, type[PluginT]]:
    _import_package_modules(package_name)
    plugins: dict[str, type[PluginT]] = {}
    for subclass in _walk_subclasses(base_cls):
        if inspect.isabstract(subclass):
            continue
        if not subclass.__module__.startswith(package_name):
            continue
        name = subclass.metadata.name
        if name in plugins:
            raise ValueError(f"Duplicate plugin name detected: {name}")
        plugins[name] = subclass
    return plugins


@lru_cache(maxsize=1)
def discover_strategy_plugins() -> dict[str, type[StrategyPlugin]]:
    return _discover("app.plugins.strategies", StrategyPlugin)


@lru_cache(maxsize=1)
def discover_risk_plugins() -> dict[str, type[RiskPlugin]]:
    return _discover("app.plugins.risks", RiskPlugin)


def list_strategy_descriptors() -> list[PluginDescriptor]:
    descriptors: list[PluginDescriptor] = []
    for name, cls in discover_strategy_plugins().items():
        descriptors.append(
            PluginDescriptor(
                name=name,
                version=cls.metadata.version,
                description=cls.metadata.description,
                plugin_type="strategy",
                parameters=cls.parameters_model().model_dump(),
            )
        )
    return sorted(descriptors, key=lambda item: item.name)


def list_risk_descriptors() -> list[PluginDescriptor]:
    descriptors: list[PluginDescriptor] = []
    for name, cls in discover_risk_plugins().items():
        descriptors.append(
            PluginDescriptor(
                name=name,
                version=cls.metadata.version,
                description=cls.metadata.description,
                plugin_type="risk",
                parameters=cls.parameters_model().model_dump(),
            )
        )
    return sorted(descriptors, key=lambda item: item.name)


def build_strategy(name: str, parameters: dict | None = None) -> StrategyPlugin:
    try:
        return discover_strategy_plugins()[name](parameters=parameters)
    except KeyError as exc:
        raise ValueError(f"Unknown strategy plugin: {name}") from exc


def build_risk_plugin(name: str, parameters: dict | None = None) -> RiskPlugin:
    try:
        return discover_risk_plugins()[name](parameters=parameters)
    except KeyError as exc:
        raise ValueError(f"Unknown risk plugin: {name}") from exc

