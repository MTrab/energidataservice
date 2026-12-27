"""Regression test: N1 (344) charge owner is selectable."""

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
}


def test_charge_owner_added() -> None:
    """Previously missing Danish net area is selectable."""
    for name, (gln, tariff_codes, chargetype) in EXPECTED.items():
        owner = CHARGEOWNERS[name]
        assert owner["gln"] == gln, name
        assert owner["type"] == tariff_codes, name
        assert owner["chargetype"] == chargetype, name
