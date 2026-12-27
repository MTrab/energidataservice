"""Regression tests: unlisted HA currency must not crash setup."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from homeassistant.helpers.template import Template

from custom_components.energidataservice import sensor as sensor_module
from custom_components.energidataservice.const import DEFAULT_TEMPLATE, DOMAIN
from custom_components.energidataservice.utils.regionhandler import RegionHandler


def test_unlisted_currency_does_not_crash() -> None:
    """An HA currency outside the hardcoded list must not raise KeyError."""
    handler = RegionHandler()
    handler.set_region("DK1", currency_override="GBP")
    assert handler.currency.name == "GBP"
    handler.set_region("DK1", currency_override="XXX")
    assert handler.currency.name == "DKK"


def test_cent_label_for_unlisted_currency() -> None:
    """Cent mode must not label hundredths with the full currency code."""
    handler = RegionHandler()
    handler.set_region("DK1", currency_override="GBP")
    assert handler.currency.cent == "GBP cent"


def test_sensor_falls_back_to_region_currency(monkeypatch) -> None:
    """Sensor must calculate and publish in DKK when HA currency is XXX.

    Goes through the real platform setup so the sensor's resolved
    currency assignment is covered: reverting it to hass.config.currency
    makes calculation target XXX (conversion silently returns the EUR
    value) while the unit still says DKK.
    """
    monkeypatch.setattr(sensor_module, "_async_migrate_unique_id", lambda *args: None)
    api = SimpleNamespace(has_co2=False, tariff_data=None, master_uuid=None)
    hass = SimpleNamespace(
        config=SimpleNamespace(currency="XXX", time_zone="Europe/Copenhagen"),
        data={DOMAIN: {"entry1": api}},
    )
    config = SimpleNamespace(
        entry_id="entry1",
        options={
            "area": "DK1",
            "pricetype": "kWh",
            "cost_template": Template(DEFAULT_TEMPLATE, hass),
        },
        data={"name": "Test", "area": "DK1", "pricetype": "kWh"},
    )
    added: list = []
    sensor_module._setup(hass, config, added.extend)
    sensor = added[0]

    # Published currency and unit agree on the DKK fallback.
    assert sensor._currency == "DKK"
    assert sensor.native_unit_of_measurement == "DKK/kWh"

    # Calculation converts EUR -> DKK (1000 EUR/MWh is about 7.46 DKK/kWh),
    # not EUR -> XXX, which would leave the value at 1.0.
    sensor._cost_template = SimpleNamespace(async_render=lambda **kwargs: 0.0)
    assert sensor._calculate(1000) == pytest.approx(7.46, rel=0.02)
