"""Carnot forecast connector."""

from __future__ import annotations

from datetime import datetime
from logging import getLogger

import homeassistant.util.dt as dt_util
import voluptuous as vol
from aiohttp import ClientTimeout
from homeassistant.const import CONF_API_KEY, CONF_EMAIL
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from ...const import INTERVAL
from .regions import REGIONS

_LOGGER = getLogger(__name__)

BASE_URL = "https://whale-app-dquqw.ondigitalocean.app/openapi/get_predict"

SOURCE_NAME = "Carnot"
CONFIG_URL = "https://www.carnot.dk"
DEFAULT_CURRENCY = "DKK"
DEFAULT_UNIT = "MWh"
REQUEST_TIMEOUT = ClientTimeout(total=30)

__all__ = ["REGIONS", "Connector", "DEFAULT_CURRENCY", "DEFAULT_UNIT"]


def config_schema(options) -> dict:
    """Return the fields required to configure Carnot."""
    return {
        vol.Required(CONF_EMAIL, default=options.get(CONF_EMAIL) or None): str,
        vol.Required(CONF_API_KEY, default=options.get(CONF_API_KEY) or None): str,
    }


async def async_validate_credentials(hass, region, options) -> str:
    """Validate Carnot credentials with a test request.

    Returns "ok", "invalid" for rejected credentials, or "unavailable"
    for connection/server failures so users are not told to check valid
    credentials during an outage.
    """
    headers = Connector._header(
        options.get(CONF_API_KEY), options.get(CONF_EMAIL), "validation"
    )
    url = f"{BASE_URL}?region={str(region).lower()}&energysource=spotprice&daysahead=7"
    try:
        client = async_get_clientsession(hass)
        async with client.get(url, headers=headers, timeout=REQUEST_TIMEOUT) as resp:
            if resp.status == 200:
                return "ok"
            if resp.status in (401, 422):
                return "invalid"
            return "unavailable"
    except Exception:  # pylint: disable=broad-except
        _LOGGER.exception("Failed to validate Carnot credentials")
        return "unavailable"


def prepare_data(indata, tz) -> list | None:  # pylint: disable=invalid-name
    """Get today prices."""
    local_tz = dt_util.get_default_time_zone()
    reslist = []
    if not isinstance(indata, type(None)):
        today = dt_util.now(local_tz).date()
        for dataset in indata:
            tmpdate = (
                datetime.fromisoformat(dataset["utctime"])
                .replace(tzinfo=dt_util.UTC)
                .astimezone(local_tz)
            )
            if tmpdate.date() > today:
                tmp = INTERVAL(dataset["prediction"], tmpdate)
                reslist.append(tmp)
        return reslist

    return None


class Connector:
    """Carnot forecast API."""

    def __init__(
        self,
        regionhandler,
        client,
        tz,
        options,
        version,  # pylint: disable=invalid-name
    ) -> None:
        """Init API connection to Carnot."""
        self.regionhandler = regionhandler
        self.client = client
        self._options = options
        self._tz = tz
        self._version = version

    async def async_get_forecast(self) -> list | None:
        """Fetch forecast data from API."""
        headers = self._header(
            self._options.get(CONF_API_KEY),
            self._options.get(CONF_EMAIL),
            self._version,
        )
        url = self._prepare_url(BASE_URL)
        _LOGGER.debug(
            "Request for '%s' at Carnot API URL: '%s'",
            self.regionhandler.region,
            url,
        )
        async with self.client.get(
            url, headers=headers, timeout=REQUEST_TIMEOUT
        ) as resp:
            if resp.status == 400:
                _LOGGER.error("API returned error 400, Bad request!")
            elif resp.status == 404:
                _LOGGER.error("API returned error 404, Not found!")
            elif resp.status == 422 or resp.status == 401:
                _LOGGER.error(
                    "API returned error %s, Validation error - check your credentials!",
                    str(resp.status),
                )
            elif resp.status == 200:
                res = await resp.json()
                predictions = res.get("predictions")
                if predictions is None:
                    _LOGGER.warning(
                        "Carnot API response contained no predictions, "
                        "no forecast available"
                    )
                    return None
                return prepare_data(predictions, self._tz)
            else:
                _LOGGER.error("API returned error %s", str(resp.status))

        return None

    @staticmethod
    def _header(apikey: str, email: str, version) -> dict:
        """Create default request header."""
        data = {
            "User-Agent": f"HomeAssistant/Energidataservice/{version}",
            "Content-Type": "application/json",
            "apikey": apikey,
            "username": email,
        }
        return data

    def _prepare_url(self, url: str) -> str:
        """Prepare and format the URL for the API request."""

        region = f"region={str(self.regionhandler.region).lower()}"
        return f"{url}?{region}&energysource=spotprice&daysahead=7"
