"""Regression tests for price unit conversion."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from custom_components.energidataservice.const import (
    MULTIPLIER_TO_UNIT,
    UNIT_TO_MULTIPLIER,
)
from custom_components.energidataservice.sensor import EnergidataserviceSensor


def _sensor(price_type: str) -> EnergidataserviceSensor:
    """Create the smallest sensor instance needed for price calculation."""
    sensor = object.__new__(EnergidataserviceSensor)
    sensor._api = SimpleNamespace(tariff_data=None)
    sensor._cent = False
    sensor._cost_template = SimpleNamespace(async_render=lambda **_kwargs: 0.0)
    sensor._currency = "EUR"
    sensor._price_type = price_type
    sensor._vat = 0
    return sensor


def test_unit_multipliers_are_consistent() -> None:
    """Every selectable price unit must have a usable, reversible multiplier."""
    assert UNIT_TO_MULTIPLIER == {"MWh": 1, "kWh": 1000, "Wh": 1000000}
    assert MULTIPLIER_TO_UNIT == {
        multiplier: unit for unit, multiplier in UNIT_TO_MULTIPLIER.items()
    }


@pytest.mark.parametrize(
    ("price_type", "expected"),
    [
        ("MWh", 250.0),
        ("kWh", 0.25),
        ("Wh", 0.00025),
    ],
)
def test_calculate_scales_price_by_selected_unit(
    price_type: str, expected: float
) -> None:
    """Upstream prices are per MWh, so MWh must not divide by zero."""
    sensor = _sensor(price_type)

    assert (
        sensor._calculate(value=250.0, fake_dt=None, default_currency="EUR")
        == expected
    )
