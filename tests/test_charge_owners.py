"""Regression tests: missing Danish charge owners are selectable."""

from __future__ import annotations

from custom_components.energidataservice.tariffs.energidataservice.chargeowners import (
    CHARGEOWNERS,
)


def test_missing_charge_owners_added() -> None:
    """Previously missing Danish net areas are selectable."""
    assert CHARGEOWNERS["Konstant (245)"]["gln"] == "5790000683345"
    assert CHARGEOWNERS["N1 (344)"]["gln"] == "5790000611003"
    assert CHARGEOWNERS["Læsø Elnet"]["gln"] == "5790001103460"
    assert CHARGEOWNERS["N1 (Kongerslev)"]["gln"] == "5790002502699"
    assert CHARGEOWNERS["Kimbrer Elnet"]["gln"] == "5790001095239"
    assert CHARGEOWNERS["Hjerting Transformatorforening"]["gln"] == "5790001095376"
