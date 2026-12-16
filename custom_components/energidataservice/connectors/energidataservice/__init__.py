"""Energi Data Service connector."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from logging import getLogger

import homeassistant.util.dt as dt_util
from async_retrying_ng import RetryError, retry

from ...const import CO2INTERVAL, CONF_RESOLUTION, INTERVAL
from .regions import CO2REGIONS, REGIONS

_LOGGER = getLogger(__name__)

BASE_URL = "https://api.energidataservice.dk/dataset/"

SOURCE_NAME = "Energi Data Service"

DEFAULT_CURRENCY = "EUR"

__all__ = ["REGIONS", "Connector", "DEFAULT_CURRENCY", "CO2REGIONS"]


def prepare_data(
    indata, date, tz, resolution: bool = False
) -> list:  # pylint: disable=invalid-name
    """Get prices in 15 minutes resolution."""
    local_tz = dt_util.get_default_time_zone()
    reslist = []

    if resolution == True:
        # Group quarters by UTC clock hour, not by list position, so a
        # missing quarter cannot shift later averages and the repeated
        # local hour at DST fallback stays two separate hours.
        hours = {}
        for item in indata:
            tmpdate = datetime.fromisoformat(item["TimeUTC"]).replace(
                tzinfo=dt_util.UTC
            )
            hour = tmpdate.replace(minute=0, second=0, microsecond=0)
            hours.setdefault(hour, []).append(float(item["DayAheadPriceEUR"]))
        for hour in sorted(hours):
            local_hour = hour.astimezone(local_tz)
            if date in local_hour.strftime("%Y-%m-%d"):
                avg_price = sum(hours[hour]) / len(hours[hour])
                reslist.append(INTERVAL(avg_price, local_hour))
    else:
        for dataset in indata:
            tmpdate = (
                datetime.fromisoformat(dataset["TimeUTC"])
                .replace(tzinfo=dt_util.UTC)
                .astimezone(local_tz)
            )
            tmp = INTERVAL(dataset["DayAheadPriceEUR"], tmpdate)
            if date in tmp.time.strftime("%Y-%m-%d"):
                reslist.append(tmp)

    return reslist


def prepare_co2_data(indata, date, tz) -> list:  # pylint: disable=invalid-name
    """Prepare the CO2 data and return a list."""
    local_tz = dt_util.get_default_time_zone()
    reslist = []
    for dataset in indata:
        tmpdate = (
            datetime.fromisoformat(dataset["Minutes5UTC"])
            .replace(tzinfo=dt_util.UTC)
            .astimezone(local_tz)
        )
        tmp = CO2INTERVAL(dataset["CO2Emission"], tmpdate)
        if date in tmp.time.strftime("%Y-%m-%d"):
            reslist.append(tmp)

    return reslist


class Connector:
    """Energi Data Service API."""

    def __init__(
        self, regionhandler, client, tz, config, version  # pylint: disable=invalid-name
    ) -> None:
        """Init API connection to Energi Data Service."""
        self.config = config
        self.regionhandler = regionhandler
        self.client = client
        self.result = {}
        self._co2_result = {}
        self._tz = tz
        self.status = 418
        self._version = version

    async def async_get_spotprices(self) -> None:
        """Fetch latest spotprices, excl. VAT and tariff."""
        headers = self._header(self._version)
        url = self._prepare_url(BASE_URL + "DayAheadPrices")
        _LOGGER.debug(
            "Request body for %s via Energi Data Service API URL: %s",
            self.regionhandler.region,
            url,
        )
        resp = await self.client.get(url, headers=headers)
        self.status = resp.status

        if resp.status == 400:
            _LOGGER.error("API returned error 400, Bad Request!")
            self.result = {}
        elif resp.status == 403:
            self.result = {}
        elif resp.status == 411:
            _LOGGER.error("API returned error 411, Invalid Request!")
            self.result = {}
        elif resp.status == 429:
            self.result = {}
        elif resp.status == 200:
            res = await resp.json()
            self.result = res["records"]

            # _LOGGER.debug(
            #     "Response for %s:\n%s",
            #     self.regionhandler.region,
            #     json.dumps(self.result, indent=2, default=str),
            # )
        elif resp.status >= 500 and resp.status <= 503:
            _LOGGER.error("API unavailable. E%s", str(resp.status))
        else:
            _LOGGER.error("API returned error %s", str(resp.status))

    async def async_get_co2emissions(self) -> None:
        """Fetch CO2 emissions."""

        if self.regionhandler.region in CO2REGIONS:
            headers = self._header(self._version)
            url = self._prepare_url(BASE_URL + "CO2EmisProg", True)
            _LOGGER.debug(
                "CO2 Request body for %s via Energi Data Service API URL: %s",
                self.regionhandler.region,
                url,
            )
            resp = await self.client.get(url, headers=headers)
            self.status = resp.status

            if resp.status == 400:
                _LOGGER.error("API returned error 400, Bad Request!")
                self.result = {}
            elif resp.status == 403:
                self.result = {}
            elif resp.status == 411:
                _LOGGER.error("API returned error 411, Invalid Request!")
                self.result = {}
            elif resp.status == 429:
                self.result = {}
            elif resp.status == 200:
                res = await resp.json()
                self._co2_result = res["records"]

                # _LOGGER.debug(
                #     "Response for %s CO2:\n%s",
                #     self.regionhandler.region,
                #     json.dumps(self._co2_result, indent=2, default=str),
                # )
            elif resp.status >= 500 and resp.status <= 503:
                _LOGGER.error("API unavailable. E%s", str(resp.status))
                self.result = {}
            else:
                _LOGGER.error("API returned error %s", str(resp.status))
                self.result = {}
        else:
            _LOGGER.debug("CO2 values not found for this region")

    @staticmethod
    def _header(version) -> dict:
        """Create default request header."""
        data = {
            "Content-Type": "application/json",
            "User-Agent": f"HomeAssistant-EnergiDataService/{version}",
        }

        return data

    def _prepare_url(self, url: str, co2: bool = False) -> str:
        """Prepare and format the URL for the API request."""
        if not co2:
            start_date = (datetime.utcnow() - timedelta(days=1)).strftime("%Y-%m-%d")
            end_date = (datetime.utcnow() + timedelta(days=2)).strftime("%Y-%m-%d")
            start = f"start={str(start_date)}"
            end = f"end={str(end_date)}"
            # limit = "limit=150"
            limit = ""
            objfilter = (
                f"filter=%7B%22PriceArea%22:%22{str(self.regionhandler.region)}%22%7D"
            )
            sort = "sort=TimeUTC%20asc"
            columns = "columns=TimeUTC,DayAheadPriceEUR"

            return f"{url}?{start}&{end}&{objfilter}&{sort}&{columns}&{limit}"
        else:
            start_date = (datetime.utcnow()).strftime("%Y-%m-%d")
            start = f"start={str(start_date)}"
            sort = "sort=Minutes5UTC%20ASC"
            objfilter = (
                f"filter=%7B%22PriceArea%22:[%22{str(self.regionhandler.region)}%22]%7D"
            )
            return f"{url}?{start}&{sort}&{objfilter}"

    @property
    def today(self) -> list:
        """Return raw dataset for today."""
        date = dt_util.now().strftime("%Y-%m-%d")
        return prepare_data(
            self.result, date, self._tz, self.config.options.get(CONF_RESOLUTION, True)
        )

    @property
    def tomorrow(self) -> list:
        """Return raw dataset for today."""
        date = (dt_util.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        return prepare_data(
            self.result, date, self._tz, self.config.options.get(CONF_RESOLUTION, True)
        )

    @property
    def co2data(self) -> list:
        """Return raw CO2 dataset."""
        date = dt_util.now().strftime("%Y-%m-%d")
        return prepare_co2_data(self._co2_result, date, self._tz)
