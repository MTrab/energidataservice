"""Regression tests for Danish charge owners."""

from __future__ import annotations

from custom_components.energidataservice.tariffs.energidataservice.chargeowners import (
    CHARGEOWNERS,
)

# Expected GLN, tariff codes (type) and charge type.
# The codes matter: async_get_tariffs sums every matching record, so an
# extra identical-price code would double-count that owner's tariff.
EXPECTED = {
    "Konstant (245)": ("5790000683345", ["C_FBTNTR_B", "C_FBTNTR_R"], ["D03"]),
    "Hjerting Transformatorforening": ("5790001095376", ["C-Tarif"], ["D03"]),
}


def test_charge_owner_added() -> None:
    """Previously missing Danish net area is selectable."""
    for name, (gln, tariff_codes, chargetype) in EXPECTED.items():
        owner = CHARGEOWNERS[name]
        assert owner["gln"] == gln, name
        assert owner["type"] == tariff_codes, name
        assert owner["chargetype"] == chargetype, name
