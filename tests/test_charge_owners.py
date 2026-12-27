"""Regression tests: missing Danish charge owners are selectable."""

from __future__ import annotations

from custom_components.energidataservice.tariffs.energidataservice.chargeowners import (
    CHARGEOWNERS,
)

# Expected GLN, tariff codes (type) and charge type for each new owner.
# The codes matter: async_get_tariffs sums every matching record, so an
# extra identical-price code would double-count that owner's tariff.
EXPECTED = {
    "Konstant (245)": ("5790000683345", ["C_FBTNTR_B", "C_FBTNTR_R"], ["D03"]),
    # N1 (344) has two identical-price Nettarif C codes; only
    # T-C-F-T-TD is included, to avoid double-counting.
    "N1 (344)": ("5790000611003", ["T-C-F-T-TD"], ["D03"]),
    "Læsø Elnet": ("5790001103460", ["43100"], ["D03"]),
    "N1 (Kongerslev)": ("5790002502699", ["C-Tarif"], ["D03"]),
    "Kimbrer Elnet": ("5790001095239", ["C-Tarif"], ["D03"]),
    "Hjerting Transformatorforening": ("5790001095376", ["C-Tarif"], ["D03"]),
}


def test_missing_charge_owners_added() -> None:
    """Previously missing Danish net areas are selectable."""
    for name, (gln, tariff_codes, chargetype) in EXPECTED.items():
        owner = CHARGEOWNERS[name]
        assert owner["gln"] == gln, name
        assert owner["type"] == tariff_codes, name
        assert owner["chargetype"] == chargetype, name
