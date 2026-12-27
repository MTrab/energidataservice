"""Regression tests: hourly averaging grouped by clock hour."""

from __future__ import annotations

from zoneinfo import ZoneInfo

import homeassistant.util.dt as dt_util

from custom_components.energidataservice.connectors.energidataservice import (
    prepare_data as eds_prepare_data,
)
from custom_components.energidataservice.connectors.nordpool import (
    prepare_data as nordpool_prepare_data,
)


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
