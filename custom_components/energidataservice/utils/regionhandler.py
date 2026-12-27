"""Utils for handling regions."""

from __future__ import annotations

import logging

from currency_converter import CurrencyConverter

from ..const import CURRENCY_LIST, REGIONS

_LOGGER = logging.getLogger(__name__)

_CONVERTER = CurrencyConverter()


class Currency:
    """Define currency class."""

    _converter: CurrencyConverter

    def __init__(self, currency: dict) -> None:
        """Initialize a new Currency object."""
        self._name = currency["name"]
        self._symbol = currency["symbol"]
        self._cent = currency["cent"]
        self._converter = _CONVERTER

    def convert(
        self, value: float, to_currency: str, from_currency: str = "EUR"
    ) -> float:
        """Do the conversion."""
        try:
            return self._converter.convert(value, from_currency, to_currency)
        except ValueError:
            _LOGGER.warning(
                "Invalid currency for conversion, returning prices in %s", self._name
            )
            return value

    @property
    def name(self) -> str:
        """Return name of currency."""
        return self._name

    @property
    def symbol(self) -> str:
        """Return symbol for currency."""
        return self._symbol

    @property
    def cent(self) -> str:
        """Return cent unit for currency."""
        return self._cent


class RegionHandler:
    """Region handler class."""

    def __init__(self, region: str | None = None) -> None:
        """Initialize the handler."""
        self._country = None
        self.currency = None
        self._region = None
        self._description = None
        self._api_region = None
        self._vat: float = 0.0

        if region:
            self.set_region(region)

    def set_region(self, region: str, currency_override: str | None = None) -> None:
        """Set region."""
        self._region = self.description_to_region(region)
        self._country = self.country_from_region(self._region)
        self._currency = self.get_country_currency(self._country)
        self._description = self.region_to_description(self._region)
        # VAT is per region, not per country (e.g. NO4 is VAT exempt).
        self._vat = (
            float(REGIONS[self._region][3])
            if self._region in REGIONS
            else self.get_country_vat(self._country)
        )
        if currency_override is not None and currency_override in CURRENCY_LIST:
            self.currency = Currency(CURRENCY_LIST[currency_override])
        elif (
            currency_override is not None and currency_override in _CONVERTER.currencies
        ):
            # Supported by the converter but not in the hardcoded list
            # (e.g. GBP, CHF): use the code as its own symbol instead of
            # crashing setup with a KeyError.
            self.currency = Currency(
                {
                    "name": currency_override,
                    "symbol": currency_override,
                    "cent": f"{currency_override} cent",
                }
            )
        else:
            if currency_override is not None:
                _LOGGER.warning(
                    "Unsupported currency %s, falling back to %s",
                    currency_override,
                    self._currency["name"] if self._currency else None,
                )
            self.currency = Currency(self._currency)

    def set_api_region(self, region: str) -> None:
        """Set API specific region."""
        self._api_region = region

    @staticmethod
    def get_countries(sort: bool = False, descending: bool = False) -> list:
        """Get list of available countries."""
        countries = []

        for region in REGIONS.items():
            country = region[1][1]
            if country not in countries:
                countries.append(country)

        return countries if not sort else sorted(countries, reverse=descending)

    @staticmethod
    def get_regions(country: str, sort: bool = False, descending: bool = False) -> list:
        """Get list of available regions in country."""
        regions = []

        for region in REGIONS.items():
            if country == region[1][1]:
                regions.append(RegionHandler.region_to_description(region[0]))

        return regions if not sort else sorted(regions, reverse=descending)

    @staticmethod
    def regions_in_country(country: str) -> str:
        """Get available regions in country."""
        regions = []

        for region in REGIONS.items():
            if country == region[1][1]:
                regions.append(region[0])

        return regions

    @staticmethod
    def region_to_description(region: str) -> str | None:
        """Get normal human readable description from region."""
        for reg in REGIONS.items():
            if reg[0] == region:
                return reg[1][2]

        return None

    @staticmethod
    def description_to_region(description: str) -> str:
        """Get region from description."""
        _LOGGER.debug("Looking up region for description: %s", description)

        for region in REGIONS.items():
            if region[1][2] == description:
                _LOGGER.debug(" - Found description in %s", region[0])
                return region[0]

        _LOGGER.debug("Couldn't match description, %s, to region!", description)
        return description

    @staticmethod
    def country_from_region(region: str) -> str | None:
        """Resolve actual country from given region."""
        _LOGGER.debug("Looking up country from region: %s", region)
        for reg in REGIONS.items():
            if reg[0] == region:
                _LOGGER.debug(" - Found region in %s", reg[1][1])
                return reg[1][1]

        _LOGGER.debug("Couldn't match region, %s, to country!", region)
        return None

    @staticmethod
    def get_country_currency(country: str) -> dict | None:
        """Get official currency of country."""
        for region in REGIONS.items():
            if country == region[1][1]:
                return region[1][0]

        return None

    @staticmethod
    def get_country_vat(country: str) -> float:
        """Get VAT amount for country."""
        for region in REGIONS.items():
            if country == region[1][1]:
                return float(region[1][3])

        return 0.0

    @property
    def country(self) -> str:
        """Return country."""
        return self._country

    @property
    def region(self) -> str:
        """Return region code."""
        return self._region

    @property
    def api_region(self) -> str:
        """Return the api specific region code."""
        return self._api_region

    @property
    def description(self) -> str:
        """Return human understandable description for the region."""
        return self._description

    @property
    def name(self) -> str:
        """Returns the region name."""
        return self._region

    @property
    def vat(self) -> str:
        """Returns the VAT of the country."""
        return self._vat
