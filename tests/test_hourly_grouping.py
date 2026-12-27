"""Regression tests: hourly averaging grouped by clock hour."""

from __future__ import annotations

from datetime import UTC, timedelta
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
    # Different price per quarter, so returning the first price of an
    # hour instead of the average would fail these assertions.
    nordpool_data = [
        {"HourUTC": "2026-12-15T12:00:00+00:00", "SpotPriceEUR": 100},
        {"HourUTC": "2026-12-15T12:15:00+00:00", "SpotPriceEUR": 120},
        # 12:30 missing
        {"HourUTC": "2026-12-15T12:45:00+00:00", "SpotPriceEUR": 140},
        {"HourUTC": "2026-12-15T13:00:00+00:00", "SpotPriceEUR": 200},
        {"HourUTC": "2026-12-15T13:15:00+00:00", "SpotPriceEUR": 220},
        {"HourUTC": "2026-12-15T13:30:00+00:00", "SpotPriceEUR": 240},
        {"HourUTC": "2026-12-15T13:45:00+00:00", "SpotPriceEUR": 260},
    ]
    # Averages of the quarters present in each clock hour.
    expected_prices = [120, 230]
    expected_starts_utc = ["2026-12-15T12:00:00+00:00", "2026-12-15T13:00:00+00:00"]

    result = nordpool_prepare_data(nordpool_data, "2026-12-15", None, True)
    assert [interval.price for interval in result] == expected_prices
    assert [
        interval.time.astimezone(UTC).isoformat() for interval in result
    ] == expected_starts_utc

    eds_data = [
        {"TimeUTC": entry["HourUTC"], "DayAheadPriceEUR": entry["SpotPriceEUR"]}
        for entry in nordpool_data
    ]
    result = eds_prepare_data(eds_data, "2026-12-15", None, True)
    assert [interval.price for interval in result] == expected_prices
    assert [
        interval.time.astimezone(UTC).isoformat() for interval in result
    ] == expected_starts_utc


def test_dst_repeated_hour_stays_separate() -> None:
    """The repeated local hour at DST fallback is two hourly prices."""
    # 2026-10-25 00:00 and 01:00 UTC are both 02:00 in Copenhagen,
    # first at UTC+02:00 (CEST), then at UTC+01:00 (CET).
    original_tz = dt_util.get_default_time_zone()
    dt_util.set_default_time_zone(ZoneInfo("Europe/Copenhagen"))
    nordpool_data = [
        {
            "HourUTC": f"2026-10-25T{hour:02d}:{minute:02d}:00+00:00",
            "SpotPriceEUR": base + step,
        }
        for hour, base in ((0, 100), (1, 200))
        for minute, step in ((0, 0), (15, 20), (30, 40), (45, 60))
    ]
    eds_data = [
        {"TimeUTC": entry["HourUTC"], "DayAheadPriceEUR": entry["SpotPriceEUR"]}
        for entry in nordpool_data
    ]
    try:
        results = [
            nordpool_prepare_data(nordpool_data, "2026-10-25", None, True),
            eds_prepare_data(eds_data, "2026-10-25", None, True),
        ]
    finally:
        dt_util.set_default_time_zone(original_tz)
    for result in results:
        assert [interval.price for interval in result] == [130, 230]
        assert [interval.time.hour for interval in result] == [2, 2]
        assert [interval.time.utcoffset() for interval in result] == [
            timedelta(hours=2),
            timedelta(hours=1),
        ]
        assert [interval.time.astimezone(UTC).isoformat() for interval in result] == [
            "2026-10-25T00:00:00+00:00",
            "2026-10-25T01:00:00+00:00",
        ]
