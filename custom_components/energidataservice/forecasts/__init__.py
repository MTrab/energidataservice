"""Dynamically load all available forecast providers."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path
from types import ModuleType

from ..const import CONF_FORECAST_PROVIDER


class Forecast:
    """Handle forecast modules."""

    def __init__(self, hass):
        """Initialize forecast handler."""
        self.hass = hass
        self._forecasts: dict[str, ModuleType] = {}

    async def load_modules(self) -> None:
        """Load available modules."""
        self._forecasts = await self.hass.async_add_executor_job(self._load_modules)

    @staticmethod
    def _load_modules() -> dict[str, ModuleType]:
        """Discover and import forecast connectors in the executor."""
        return {
            path.name: import_module(f".{path.name}", __name__)
            for path in sorted(Path(__file__).parent.iterdir())
            if path.name.isidentifier() and (path / "__init__.py").is_file()
        }

    def get_connectors(self, region: str) -> dict[str, ModuleType]:
        """Get the connectors available for this region."""
        return {
            name: module
            for name, module in self._forecasts.items()
            if region in module.REGIONS
        }

    @staticmethod
    def selected_provider(options) -> str:
        """Get the selected provider, defaulting to Carnot for existing entries."""
        return options.get(CONF_FORECAST_PROVIDER, "carnot")
