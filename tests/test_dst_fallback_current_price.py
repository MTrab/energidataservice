"""Regression test for current_price on the DST fall-back (25-hour) day."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from homeassistant.util import dt as dt_utils

from custom_components.energidataservice.const import (
    ATTR_CURRENT_PRICE_BREAKDOWN,
    ATTR_RAW_TODAY,
    CONF_RESOLUTION,
    INTERVAL,
)
from test_sensor_concurrency import CONVERSION_FACTOR, ControlledHass, _sensor

CEST = timezone(timedelta(hours=2))
CET = timezone(timedelta(hours=1))
COPENHAGEN = ZoneInfo("Europe/Copenhagen")


def _dst_fallback_today() -> list[INTERVAL]:
    """Build a 25-entry hourly dataset like the one produced on DST fall-back day.

    Hour 02 occurs twice (once in CEST, once in CET), matching the real
    data returned by the API on the day clocks go back.
    """
    data = [
        INTERVAL(float(hour), datetime(2026, 10, 25, hour, tzinfo=CEST))
        for hour in range(3)
    ]
    data += [
        INTERVAL(float(hour) + 100, datetime(2026, 10, 25, hour, tzinfo=CET))
        for hour in range(2, 24)
    ]
    return data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("hour", "fold", "expected_index"),
    [(2, 0, 2), (2, 1, 3), (15, 0, 16)],
    ids=["first-02", "second-02", "afternoon"],
)
async def test_current_price_matches_breakdown_on_dst_fallback_day(
    monkeypatch, hour: int, fold: int, expected_index: int
) -> None:
    """Publish the price and the breakdown from the same interval on a 25-hour day."""
    hass = ControlledHass()
    hass.release_first_job.set()
    today = _dst_fallback_today()
    sensor = _sensor(hass, today)
    sensor._config.options[CONF_RESOLUTION] = True
    sensor.async_write_ha_state = lambda: None
    now = datetime(2026, 10, 25, hour, 30, tzinfo=COPENHAGEN, fold=fold)
    monkeypatch.setattr(dt_utils, "now", lambda: now)
    monkeypatch.setattr(dt_utils, "DEFAULT_TIME_ZONE", COPENHAGEN)

    await sensor.validate_data()

    expected_price = today[expected_index].price * CONVERSION_FACTOR
    assert sensor.native_value == pytest.approx(expected_price)
    attributes = sensor.extra_state_attributes
    breakdown = attributes[ATTR_CURRENT_PRICE_BREAKDOWN]
    assert breakdown == attributes[ATTR_RAW_TODAY][expected_index]
    assert breakdown["hour"] == today[expected_index].time
    assert breakdown["price"] == round(expected_price, 3)
