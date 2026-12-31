"""Spotforecast.eu price forecast connector."""

from __future__ import annotations

from datetime import datetime
from logging import getLogger
from math import isfinite

import voluptuous as vol
from aiohttp import ClientError, ClientTimeout
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from ...const import CONF_SPOTFORECAST_API_KEY, INTERVAL
from .regions import REGIONS

_LOGGER = getLogger(__name__)

BASE_URL = "https://api.spotforecast.eu/v1/forecast"
SOURCE_NAME = "Spotforecast.eu"
CONFIG_URL = "https://spotforecast.eu/en/signup"
DEFAULT_CURRENCY = "EUR"
REQUEST_TIMEOUT = ClientTimeout(total=30)

__all__ = ["REGIONS", "Connector", "DEFAULT_CURRENCY"]


def config_schema(options) -> dict:
    """Return the field required to configure Spotforecast.eu."""
    return {
        vol.Required(
            CONF_SPOTFORECAST_API_KEY,
            default=options.get(CONF_SPOTFORECAST_API_KEY) or None,
        ): str,
    }


def _request_forecast(client, region: str, api_key: str, horizon: int):
    """Request hourly forecasts in EUR/MWh."""
    return client.get(
        BASE_URL,
        params={
            "zone": region,
            "horizon": horizon,
            "resolution": "PT60M",
            "unit": "EUR/MWh",
            "quantiles": "false",
        },
        headers={"X-API-Key": api_key},
        timeout=REQUEST_TIMEOUT,
        allow_redirects=False,
        raise_for_status=False,
    )


async def async_validate_credentials(hass, region, options) -> str:
    """Validate the API key with a one-day request for the selected zone."""
    api_key = (options.get(CONF_SPOTFORECAST_API_KEY) or "").strip()
    if not api_key or not api_key.isprintable():
        return "invalid"

    try:
        client = async_get_clientsession(hass)
        async with _request_forecast(client, region, api_key, horizon=1) as resp:
            if resp.status == 200:
                return "ok"
            if resp.status == 401:
                return "invalid"
            return "unavailable"
    except (ClientError, TimeoutError):
        return "unavailable"


def prepare_data(data, tz) -> list[INTERVAL] | None:
    """Convert modelled hourly prices to local intervals."""
    if data["unit"] != "EUR/MWh" or data["resolution"] != "PT60M":
        return None

    points = data["points"]
    if not isinstance(points, list):
        return None

    intervals = []
    for point in points:
        if point["origin"] != "forecast":
            continue
        timestamp = datetime.fromisoformat(point["start"])
        price = point["value"]
        if timestamp.tzinfo is None or not isfinite(price):
            return None
        intervals.append(INTERVAL(price, timestamp.astimezone(tz)))
    return intervals


class Connector:
    """Spotforecast.eu forecast API."""

    def __init__(self, regionhandler, client, tz, options, _version) -> None:
        """Initialize the Spotforecast.eu connector."""
        self.regionhandler = regionhandler
        self.client = client
        self._tz = tz
        self._api_key = (options.get(CONF_SPOTFORECAST_API_KEY) or "").strip()

    async def async_get_forecast(self) -> list[INTERVAL] | None:
        """Fetch forecast data from the API."""
        if not self._api_key or not self._api_key.isprintable():
            _LOGGER.warning("Configure a Spotforecast.eu API key to fetch forecasts")
            return None

        async with _request_forecast(
            self.client, self.regionhandler.region, self._api_key, horizon=7
        ) as resp:
            if resp.status == 401:
                _LOGGER.warning(
                    "Spotforecast.eu rejected the API key. Check it in the integration options"
                )
                return None
            if resp.status != 200:
                _LOGGER.warning(
                    "Spotforecast.eu forecast request failed (HTTP %s)", resp.status
                )
                return None

            try:
                forecasts = prepare_data(await resp.json(), self._tz)
            except (KeyError, OverflowError, TypeError, ValueError):
                forecasts = None

        if forecasts is None:
            _LOGGER.warning("Spotforecast.eu returned an invalid forecast")
        return forecasts
