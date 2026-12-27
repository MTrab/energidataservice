"""Regression tests: unlisted HA currency must not crash setup."""

from __future__ import annotations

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
