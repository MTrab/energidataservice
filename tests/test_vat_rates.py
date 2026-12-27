"""Regression tests: current VAT rates, looked up per region."""

from __future__ import annotations

from custom_components.energidataservice.const import REGIONS
from custom_components.energidataservice.utils.regionhandler import RegionHandler


def test_vat_rates_are_current_and_per_region() -> None:
    """Stale VAT rates are fixed and NO4 uses its own exempt rate."""
    assert REGIONS["FI"][3] == 0.255
    assert REGIONS["EE"][3] == 0.24
    assert REGIONS["FR"][3] == 0.20
    assert REGIONS["BE"][3] == 0.06
    assert RegionHandler("NO4").vat == 0.0
    assert RegionHandler("NO1").vat == 0.25
