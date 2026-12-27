"""Regression tests for Danish charge owners."""

from __future__ import annotations

from custom_components.energidataservice.tariffs.energidataservice.chargeowners import (
    CHARGEOWNERS,
)

# Expected GLN, tariff codes (type) and charge type.
# The codes matter: async_get_tariffs sums every matching record, so an
# extra identical-price code would double-count that owner's tariff.
EXPECTED = {
    # N1 (344) has two identical-price Nettarif C codes; only
    # T-C-F-T-TD is included, to avoid double-counting.
    "N1 (344)": ("5790000611003", ["T-C-F-T-TD"], ["D03"]),
    "Kimbrer Elnet": ("5790001095239", ["C-Tarif"], ["D03"]),
    "Læsø Elnet": ("5790001103460", ["43100"], ["D03"]),
    "N1 (Kongerslev)": ("5790002502699", ["C-Tarif"], ["D03"]),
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

    # The old entry is kept, with the company name updated, so existing
    # selections continue to work.
    old = CHARGEOWNERS["El-net Kongerslev"]
    assert old["gln"] == "5790002502699"
    assert old["company"] == "N1 A/S - 016"
    assert old["type"] == ["C-Tarif"]
    assert old["chargetype"] == ["D03"]
