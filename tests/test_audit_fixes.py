"""Regression tests for audit fixes: VAT, currency, grouping, Poland."""

from __future__ import annotations

from zoneinfo import ZoneInfo

import homeassistant.util.dt as dt_util
import pytest

from custom_components.energidataservice.connectors.energidataservice import (
    prepare_data as eds_prepare_data,
)
from custom_components.energidataservice.connectors.nordpool import (
    prepare_data as nordpool_prepare_data,
)
from custom_components.energidataservice.const import REGIONS
from custom_components.energidataservice.tariffs.energidataservice.chargeowners import (
    CHARGEOWNERS,
)
from custom_components.energidataservice.utils.regionhandler import RegionHandler


def test_vat_rates_are_current_and_per_region() -> None:
    """Stale VAT rates are fixed and NO4 uses its own exempt rate."""
    assert REGIONS["FI"][3] == 0.255
    assert REGIONS["EE"][3] == 0.24
    assert REGIONS["FR"][3] == 0.20
    assert REGIONS["BE"][3] == 0.06
    assert RegionHandler("NO4").vat == 0.0
    assert RegionHandler("NO1").vat == 0.25


def test_poland_region() -> None:
    """Poland is a selectable Nord Pool region with PLN and 23% VAT."""
    handler = RegionHandler("PL")
    assert handler.country == "Poland"
    assert handler.currency.name == "PLN"
    assert handler.vat == 0.23


def test_unlisted_currency_does_not_crash() -> None:
    """An HA currency outside the hardcoded list must not raise KeyError."""
    handler = RegionHandler()
    handler.set_region("DK1", currency_override="GBP")
    assert handler.currency.name == "GBP"
    handler.set_region("DK1", currency_override="XXX")
    assert handler.currency.name == "DKK"


def test_hourly_grouping_uses_clock_hour() -> None:
    """A missing quarter must not shift later hourly averages."""
    nordpool_data = [
        {"HourUTC": "2026-12-15T12:00:00+00:00", "SpotPriceEUR": 100},
        {"HourUTC": "2026-12-15T12:15:00+00:00", "SpotPriceEUR": 100},
        # 12:30 missing
        {"HourUTC": "2026-12-15T12:45:00+00:00", "SpotPriceEUR": 100},
        {"HourUTC": "2026-12-15T13:00:00+00:00", "SpotPriceEUR": 200},
        {"HourUTC": "2026-12-15T13:15:00+00:00", "SpotPriceEUR": 200},
        {"HourUTC": "2026-12-15T13:30:00+00:00", "SpotPriceEUR": 200},
        {"HourUTC": "2026-12-15T13:45:00+00:00", "SpotPriceEUR": 200},
    ]
    result = nordpool_prepare_data(nordpool_data, "2026-12-15", None, True)
    prices = [interval.price for interval in result]
    assert prices == [100, 200]

    eds_data = [
        {"TimeUTC": entry["HourUTC"], "DayAheadPriceEUR": entry["SpotPriceEUR"]}
        for entry in nordpool_data
    ]
    result = eds_prepare_data(eds_data, "2026-12-15", None, True)
    assert [interval.price for interval in result] == [100, 200]


def test_missing_charge_owners_added() -> None:
    """Previously missing Danish net areas are selectable."""
    assert CHARGEOWNERS["Konstant (245)"]["gln"] == "5790000683345"
    assert CHARGEOWNERS["N1 (344)"]["gln"] == "5790000611003"
    assert CHARGEOWNERS["Læsø Elnet"]["gln"] == "5790001103460"
    assert CHARGEOWNERS["N1 (Kongerslev)"]["gln"] == "5790002502699"
    assert CHARGEOWNERS["Kimbrer Elnet"]["gln"] == "5790001095239"
    assert CHARGEOWNERS["Hjerting Transformatorforening"]["gln"] == "5790001095376"


def test_dst_repeated_hour_stays_separate() -> None:
    """The repeated local hour at DST fallback is two hourly prices."""
    # 2026-10-25 00:00 and 01:00 UTC are both 02:00 in Copenhagen.
    original_tz = dt_util.get_default_time_zone()
    dt_util.set_default_time_zone(ZoneInfo("Europe/Copenhagen"))
    data = [
        {"HourUTC": f"2026-10-25T{hour:02d}:{minute:02d}:00+00:00", "SpotPriceEUR": price}
        for hour, price in ((0, 100), (1, 200))
        for minute in (0, 15, 30, 45)
    ]
    try:
        result = nordpool_prepare_data(data, "2026-10-25", None, True)
    finally:
        dt_util.set_default_time_zone(original_tz)
    assert [interval.price for interval in result] == [100, 200]
    assert [interval.time.hour for interval in result] == [2, 2]


def test_cent_label_for_unlisted_currency() -> None:
    """Cent mode must not label hundredths with the full currency code."""
    handler = RegionHandler()
    handler.set_region("DK1", currency_override="GBP")
    assert handler.currency.cent == "GBP cent"


class _FakeResponse:
    def __init__(self, status):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _FakeSession:
    def __init__(self, status=None, error=None):
        self._status = status
        self._error = error

    def get(self, url, headers=None, timeout=None):
        if self._error is not None:
            raise self._error
        return _FakeResponse(self._status)


@pytest.mark.asyncio
async def test_carnot_credential_validation(monkeypatch) -> None:
    """Validator distinguishes accepted, rejected and unavailable."""
    from custom_components.energidataservice.forecasts import carnot

    options = {"email": "user@example.com", "api_key": "key"}
    for status, expected in ((200, "ok"), (401, "invalid"), (503, "unavailable")):
        monkeypatch.setattr(
            carnot, "async_get_clientsession", lambda hass, s=status: _FakeSession(s)
        )
        assert await carnot.async_validate_credentials(None, "DK1", options) == expected
    monkeypatch.setattr(
        carnot,
        "async_get_clientsession",
        lambda hass: _FakeSession(error=TimeoutError()),
    )
    assert await carnot.async_validate_credentials(None, "DK1", options) == "unavailable"
