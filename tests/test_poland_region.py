"""Regression tests: Poland region with PLN and 23% VAT."""

from __future__ import annotations

from custom_components.energidataservice.connectors.nordpool.regions import (
    REGIONS as NORDPOOL_REGIONS,
)
from custom_components.energidataservice.utils.regionhandler import RegionHandler


def test_poland_region() -> None:
    """Poland is a selectable Nord Pool region with PLN and 23% VAT."""
    handler = RegionHandler("PL")
    assert handler.country == "Poland"
    assert handler.currency.name == "PLN"
    assert handler.vat == 0.23
    # Without PL here the Nord Pool connector cannot fetch Polish prices.
    assert "PL" in NORDPOOL_REGIONS
