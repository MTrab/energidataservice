"""Define config schema."""

# pylint: disable=dangerous-default-value
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)

from ..const import (
    ATTR_RESOLUTION_60MIN,
    CONF_AREA,
    CONF_COUNTRY,
    CONF_CURRENCY_IN_CENT,
    CONF_DECIMALS,
    CONF_ENABLE_FORECAST,
    CONF_ENABLE_TARIFFS,
    CONF_FIXED_PRICE_VALUE,
    CONF_FIXED_PRICE_VAT,
    CONF_FORECAST_PROVIDER,
    CONF_PRICETYPE,
    CONF_RESOLUTION,
    CONF_TARIFF_CHARGE_OWNER,
    CONF_TEMPLATE,
    CONF_VAT,
    UNIT_TO_MULTIPLIER,
)
from ..forecasts import Forecast
from .regionhandler import RegionHandler
from .tariffhandler import TariffHandler

_LOGGER = logging.getLogger(__name__)


def list_to_str(data: list[Any]) -> str:
    """Convert an int list to a string."""
    return " ".join([str(i) for i in data])


def energidataservice_config_option_initial_schema(options: ConfigEntry = {}) -> dict:
    """Return a shcema for initial configuration options."""
    if not options:
        options = {
            CONF_NAME: "Energi Data Service",
            CONF_COUNTRY: None,
        }

    schema = {
        vol.Optional(CONF_NAME, default=options.get(CONF_NAME)): str,
        vol.Required(CONF_COUNTRY, default=options.get(CONF_COUNTRY)): vol.In(
            RegionHandler.get_countries(True)
        ),
    }

    _LOGGER.debug("Schema: %s", schema)
    return schema


def energidataservice_config_option_info_schema(options: ConfigEntry = {}) -> dict:
    """Return a schema for info configuration options."""
    _LOGGER.debug("Selected country: %s", options.get(CONF_COUNTRY))
    _LOGGER.debug("Selected area: %s", options.get(CONF_AREA))
    if options.get(CONF_COUNTRY) == "Fixed Price":
        info_options = {
            CONF_NAME: options.get(CONF_NAME),
            CONF_COUNTRY: options.get(CONF_COUNTRY) or None,
            CONF_FIXED_PRICE_VALUE: (
                float(options.get(CONF_FIXED_PRICE_VALUE) / 1000)
                if CONF_FIXED_PRICE_VALUE in options
                else 0
            ),
            CONF_FIXED_PRICE_VAT: (
                float(options.get(CONF_FIXED_PRICE_VAT))
                if CONF_FIXED_PRICE_VAT in options
                else 0
            ),
            CONF_CURRENCY_IN_CENT: (
                options.get(CONF_CURRENCY_IN_CENT)
                if not isinstance(options.get(CONF_CURRENCY_IN_CENT), type(None))
                else False
            ),
            CONF_DECIMALS: (
                options.get(CONF_DECIMALS) if CONF_DECIMALS in options else 3
            ),
            CONF_PRICETYPE: (
                options.get(CONF_PRICETYPE) if CONF_PRICETYPE in options else "kWh"
            ),
            CONF_TEMPLATE: (
                options.get(CONF_TEMPLATE) if CONF_TEMPLATE in options else ""
            ),
        }

        schema = {
            vol.Required(
                CONF_FIXED_PRICE_VALUE, default=info_options.get(CONF_FIXED_PRICE_VALUE)
            ): vol.Coerce(float),
            vol.Required(
                CONF_FIXED_PRICE_VAT, default=info_options.get(CONF_FIXED_PRICE_VAT)
            ): vol.Coerce(float),
            vol.Required(
                CONF_CURRENCY_IN_CENT,
                default=info_options.get(CONF_CURRENCY_IN_CENT) or False,
            ): bool,
            vol.Optional(
                CONF_DECIMALS, default=info_options.get(CONF_DECIMALS)
            ): vol.Coerce(int),
            vol.Optional(
                CONF_PRICETYPE, default=info_options.get(CONF_PRICETYPE)
            ): vol.In(list(UNIT_TO_MULTIPLIER.keys())),
            vol.Optional(CONF_TEMPLATE, default=info_options.get(CONF_TEMPLATE)): str,
        }
    else:
        _LOGGER.debug("Not Fixed Price so doing what is needed")
        info_options = {
            CONF_NAME: options.get(CONF_NAME),
            CONF_COUNTRY: (
                options.get(CONF_COUNTRY)
                or RegionHandler.country_from_region(options.get(CONF_AREA))
            )
            or RegionHandler.country_from_region(
                RegionHandler.description_to_region(options.get(CONF_AREA))
            )
            or None,
            CONF_AREA: options.get(CONF_AREA) if CONF_AREA in options else None,
            CONF_CURRENCY_IN_CENT: (
                options.get(CONF_CURRENCY_IN_CENT)
                if not isinstance(options.get(CONF_CURRENCY_IN_CENT), type(None))
                else False
            ),
            CONF_DECIMALS: (
                options.get(CONF_DECIMALS) if CONF_DECIMALS in options else 3
            ),
            CONF_PRICETYPE: (
                options.get(CONF_PRICETYPE) if CONF_PRICETYPE in options else "kWh"
            ),
            CONF_TEMPLATE: (
                options.get(CONF_TEMPLATE) if CONF_TEMPLATE in options else ""
            ),
            CONF_VAT: (
                options.get(CONF_VAT)
                if not isinstance(options.get(CONF_VAT), type(None))
                else True
            ),
            CONF_RESOLUTION: (
                options.get(CONF_RESOLUTION)
                if CONF_RESOLUTION in options
                else ATTR_RESOLUTION_60MIN
            ),
        }

        schema = {
            vol.Required(CONF_AREA, default=info_options.get(CONF_AREA)): vol.In(
                RegionHandler.get_regions(info_options.get(CONF_COUNTRY), True)
            ),
            vol.Required(CONF_VAT, default=info_options.get(CONF_VAT)): bool,
            vol.Required(
                CONF_CURRENCY_IN_CENT,
                default=info_options.get(CONF_CURRENCY_IN_CENT) or False,
            ): bool,
            vol.Required(
                CONF_RESOLUTION,
                default=info_options.get(CONF_RESOLUTION) or False,
            ): bool,
            vol.Optional(
                CONF_DECIMALS, default=info_options.get(CONF_DECIMALS)
            ): vol.Coerce(int),
            vol.Optional(
                CONF_PRICETYPE, default=info_options.get(CONF_PRICETYPE)
            ): vol.In(list(UNIT_TO_MULTIPLIER.keys())),
            vol.Optional(CONF_TEMPLATE, default=info_options.get(CONF_TEMPLATE)): str,
        }

    _LOGGER.debug("Schema: %s", schema)
    return schema


async def energidataservice_config_option_extras(hass, options) -> dict:
    """Return extras available for the selected region."""
    region = RegionHandler.description_to_region(options.get(CONF_AREA))
    forecasts = Forecast(hass)
    await forecasts.load_modules()
    connectors = forecasts.get_connectors(region)
    chargeowners = await TariffHandler.get_chargeowners(region, hass)

    schema = {}
    if connectors:
        schema[
            vol.Required(
                CONF_ENABLE_FORECAST, default=options.get(CONF_ENABLE_FORECAST) or False
            )
        ] = bool

    if len(connectors) > 1:
        selected = Forecast.selected_provider(options)
        schema[
            vol.Required(
                CONF_FORECAST_PROVIDER,
                default=selected if selected in connectors else next(iter(connectors)),
            )
        ] = SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=name, label=module.SOURCE_NAME)
                    for name, module in connectors.items()
                ]
            )
        )

    if chargeowners:
        schema[
            vol.Required(
                CONF_ENABLE_TARIFFS, default=options.get(CONF_ENABLE_TARIFFS) or False
            )
        ] = bool

    return schema


async def energidataservice_config_option_tariff_settings(
    hass,
    options: ConfigEntry = None,
) -> dict:
    """Return a schema for Eloverblik API configuration."""
    if options is None:
        options = {CONF_TARIFF_CHARGE_OWNER: None}

    tariff_options = await TariffHandler.get_chargeowners(
        RegionHandler.description_to_region(options.get(CONF_AREA)), hass, True
    )
    schema = {
        vol.Required(
            CONF_TARIFF_CHARGE_OWNER,
            default=options.get(CONF_TARIFF_CHARGE_OWNER),
        ): vol.In(tariff_options),
    }

    _LOGGER.debug("Schema: %s", schema)
    return schema
