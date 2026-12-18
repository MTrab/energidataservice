"""Grønnere Elforbrug forecast connector."""

from __future__ import annotations

from datetime import UTC, datetime
from logging import getLogger

from aiohttp import ClientTimeout

from ...const import INTERVAL
from .regions import REGIONS

_LOGGER = getLogger(__name__)

BASE_URL = (
    "https://raw.githubusercontent.com/solmoller/Spotprisprognose/main/prognose.json"
)
SOURCE_NAME = "Grønnere Elforbrug"
DEFAULT_CURRENCY = "EUR"
REQUEST_TIMEOUT = ClientTimeout(total=30)

__all__ = ["REGIONS", "Connector", "DEFAULT_CURRENCY"]


class Connector:
    """Grønnere Elforbrug forecast API."""

    def __init__(self, regionhandler, client, tz, _options, version) -> None:
        """Initialize the forecast connector."""
        self.regionhandler = regionhandler
        self.client = client
        self._tz = tz
        self._version = version

    async def async_get_forecast(self) -> list | None:
        """Fetch hourly spot price predictions for the selected region."""
        region = self.regionhandler.region
        headers = {"User-Agent": f"HomeAssistant/Energidataservice/{self._version}"}
        try:
            async with self.client.get(
                BASE_URL, headers=headers, timeout=REQUEST_TIMEOUT
            ) as response:
                response.raise_for_status()
                # GitHub serves the JSON feed as text/plain.
                data = await response.json(content_type=None)

            prices = []
            for entry in data[region]:
                timestamp = datetime.fromisoformat(entry["Time"])
                timestamp = timestamp.replace(tzinfo=timestamp.tzinfo or UTC)
                prices.append(
                    INTERVAL(float(entry["Price"]), timestamp.astimezone(self._tz))
                )
        except (KeyError, TypeError, ValueError):
            _LOGGER.warning("Invalid Grønnere Elforbrug forecast data for %s", region)
            return None

        return prices
