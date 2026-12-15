"""Config flow for Energi Data Service spot prices."""

from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_utils
from jinja2 import pass_context

from . import async_setup_entry, async_unload_entry
from .const import (
    CONF_AREA,
    CONF_COUNTRY,
    CONF_ENABLE_FORECAST,
    CONF_ENABLE_TARIFFS,
    CONF_FIXED_PRICE_VALUE,
    CONF_FORECAST_PROVIDER,
    CONF_TEMPLATE,
    DEFAULT_TEMPLATE,
    DK_NETOPERATORS,
    DOMAIN,
    GITHUB_URL,
)
from .forecasts import Forecast
from .utils.configuration_schema import (
    energidataservice_config_option_extras,
    energidataservice_config_option_info_schema,
    energidataservice_config_option_initial_schema,
    energidataservice_config_option_tariff_settings,
)
from .utils.regionhandler import RegionHandler

_LOGGER = logging.getLogger(__name__)


async def _forecast_credentials(hass, options) -> dict | None:
    """Select the forecast connector and build its credentials form if needed."""
    forecasts = Forecast(hass)
    await forecasts.load_modules()
    region = RegionHandler.description_to_region(options.get(CONF_AREA))
    connectors = forecasts.get_connectors(region)

    provider = Forecast.selected_provider(options)
    if len(connectors) == 1:
        provider = next(iter(connectors))

    module = connectors.get(provider)
    if module is None:
        return None

    options[CONF_FORECAST_PROVIDER] = provider
    if not hasattr(module, "config_schema"):
        return None

    return {
        "step_id": "forecast_credentials",
        "data_schema": vol.Schema(module.config_schema(options)),
        "description_placeholders": {
            "provider": module.SOURCE_NAME,
            "forecast_url": module.CONFIG_URL,
        },
    }


async def _validate_forecast_credentials(hass, options) -> str:
    """Validate forecast credentials if the provider supports it."""
    forecasts = Forecast(hass)
    await forecasts.load_modules()
    region = RegionHandler.description_to_region(options.get(CONF_AREA))
    connectors = forecasts.get_connectors(region)
    provider = Forecast.selected_provider(options)
    if len(connectors) == 1:
        provider = next(iter(connectors))
    module = connectors.get(provider)
    if module is None or not hasattr(module, "async_validate_credentials"):
        return "ok"
    return await module.async_validate_credentials(hass, region, options)


class EnergidataserviceOptionsFlowHandler(config_entries.OptionsFlow):
    """Energidataservice config flow options handler."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize Energidataservice options flow."""
        self._errors = {}
        # Cast from MappingProxy to dict to allow update.
        self.options = dict(config_entry.options)

    def get_country(self) -> str:
        """Get country value."""
        return self.config_entry.options.get(
            CONF_COUNTRY,
            RegionHandler.country_from_region(self.config_entry.options.get(CONF_AREA))
            or RegionHandler.country_from_region(
                RegionHandler.description_to_region(
                    self.config_entry.options.get(CONF_AREA)
                )
            ),
        )

    async def async_step_init(self, user_input=None):  # pylint: disable=unused-argument
        """Handle options flow."""
        schema = energidataservice_config_option_info_schema(self.config_entry.options)

        return self.async_show_form(
            step_id="region",
            data_schema=vol.Schema(schema),
            errors=self._errors,
            description_placeholders={
                "name": self.config_entry.data[CONF_NAME],
                "country": self.get_country(),
            },
        )

    async def _do_update(
        self,
        *args,
        **kwargs,  # pylint: disable=unused-argument
    ) -> None:
        """Update after settings change."""
        await async_unload_entry(self.hass, self.config_entry)
        await async_setup_entry(self.hass, self.config_entry)

    async def async_step_enable_extras(
        self, user_input: Any | None = None
    ) -> FlowResult:
        """Handle extras options flow."""
        self._errors = {}

        if user_input is not None:
            self.options.update(user_input)
            if user_input.get(CONF_ENABLE_FORECAST):
                return await self.async_step_forecast_credentials()
            return await self._finish_extras()

        schema = await energidataservice_config_option_extras(self.hass, self.options)
        return self._show_extras(schema)

    def _show_extras(self, schema: dict) -> FlowResult:
        """Show the options available in the selected region."""
        return self.async_show_form(
            step_id="enable_extras",
            data_schema=vol.Schema(schema),
            errors=self._errors,
            description_placeholders={
                "name": self.options[CONF_NAME],
                "country": self.get_country(),
                "github_url": GITHUB_URL,
                "dk_netoperators": DK_NETOPERATORS,
            },
        )

    async def async_step_forecast_credentials(
        self, user_input: Any | None = None
    ) -> FlowResult:
        """Handle credentials for the selected forecast connector."""
        if user_input is not None:
            self.options.update(user_input)
            validation = await _validate_forecast_credentials(
                self.hass, self.options
            )
            if validation != "ok":
                self._errors = {
                    "base": (
                        "invalid_forecast_credentials"
                        if validation == "invalid"
                        else "cannot_connect"
                    )
                }
                form = await _forecast_credentials(self.hass, self.options)
                if form:
                    return self.async_show_form(errors=self._errors, **form)
        elif form := await _forecast_credentials(self.hass, self.options):
            return self.async_show_form(errors=self._errors, **form)

        return await self._finish_extras()

    async def _finish_extras(self) -> FlowResult:
        """Show tariff settings or save the options."""
        if self.options.get(CONF_ENABLE_TARIFFS):
            return await self.async_step_tariff_settings()

        async_call_later(self.hass, 2, self._do_update)
        return self.async_create_entry(
            title=self.options.get(CONF_NAME),
            data=self.options,
        )

    async def async_step_tariff_settings(
        self, user_input: Any | None = None
    ) -> FlowResult:
        """Handle Tariff Settings."""
        self._errors = {}

        if user_input is not None:
            self.options.update(user_input)

            async_call_later(self.hass, 2, self._do_update)
            return self.async_create_entry(
                title=self.options.get(CONF_NAME),
                data=self.options,
            )

        creds = await energidataservice_config_option_tariff_settings(
            self.hass, self.options
        )
        return self.async_show_form(
            step_id="tariff_settings",
            data_schema=vol.Schema(creds),
            errors=self._errors,
            description_placeholders={
                "name": self.config_entry.data[CONF_NAME],
                "country": self.get_country(),
                "github_url": GITHUB_URL,
                "dk_netoperators": DK_NETOPERATORS,
            },
        )

    async def async_step_region(self, user_input: Any | None = None) -> FlowResult:
        """Handle region options flow."""

        self._errors = {}

        if user_input is not None:
            if CONF_FIXED_PRICE_VALUE in user_input:
                user_input[CONF_FIXED_PRICE_VALUE] = (
                    user_input[CONF_FIXED_PRICE_VALUE] * 1000
                )

            self.options.update(user_input)
            template_ok = False
            if user_input[CONF_TEMPLATE] in (None, ""):
                user_input[CONF_TEMPLATE] = DEFAULT_TEMPLATE
            else:
                # Check if template for additional costs is valid or not
                user_input[CONF_TEMPLATE] = re.sub(
                    r"\s{2,}", "", user_input[CONF_TEMPLATE]
                )

            template_ok = await _validate_template(self.hass, user_input[CONF_TEMPLATE])
            if template_ok:
                schema = await energidataservice_config_option_extras(
                    self.hass, self.options
                )
                for option in (CONF_ENABLE_FORECAST, CONF_ENABLE_TARIFFS):
                    if option not in schema and self.options.get(option):
                        self.options[option] = False
                if schema:
                    return self._show_extras(schema)

                async_call_later(self.hass, 2, self._do_update)
                return self.async_create_entry(
                    title=self.options.get(CONF_NAME),
                    data=self.options,
                )
            else:
                self._errors["base"] = "invalid_template"
        schema = energidataservice_config_option_info_schema(self.config_entry.options)
        return self.async_show_form(
            step_id="region",
            data_schema=vol.Schema(schema),
            errors=self._errors,
            description_placeholders={
                "name": self.config_entry.data[CONF_NAME],
                "country": self.get_country(),
                "github_url": GITHUB_URL,
                "dk_netoperators": DK_NETOPERATORS,
            },
        )


class EnergidataserviceConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Energi Data Service."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> EnergidataserviceOptionsFlowHandler:
        """Get the options flow for this handler."""
        return EnergidataserviceOptionsFlowHandler(config_entry)

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._errors = {}
        self.user_input = {}

    async def async_step_user(self, user_input: Any | None = None) -> FlowResult:
        """Handle the initial config flow step."""
        self._errors = {}

        if user_input is not None:
            self.user_input = user_input
            return await self.async_step_region()

        schema = energidataservice_config_option_initial_schema()
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema(schema), errors=self._errors
        )

    async def async_step_region(self, user_input: Any | None = None) -> FlowResult:
        """Handle step 2, setting region and templates."""
        self._errors = {}

        if user_input is not None:
            if CONF_FIXED_PRICE_VALUE in user_input:
                user_input[CONF_FIXED_PRICE_VALUE] = (
                    user_input[CONF_FIXED_PRICE_VALUE] * 1000
                )

            user_input = {**user_input, **self.user_input}
            self.user_input = user_input
            await self.async_set_unique_id(user_input[CONF_NAME])
            self._abort_if_unique_id_configured()

            template_ok = False
            if user_input[CONF_TEMPLATE] in (None, ""):
                user_input[CONF_TEMPLATE] = DEFAULT_TEMPLATE
            else:
                # Check if template for additional costs is valid or not
                user_input[CONF_TEMPLATE] = re.sub(
                    r"\s{2,}", "", user_input[CONF_TEMPLATE]
                )

            template_ok = await _validate_template(self.hass, user_input[CONF_TEMPLATE])
            self._async_abort_entries_match({CONF_NAME: user_input[CONF_NAME]})
            if template_ok:
                schema = await energidataservice_config_option_extras(
                    self.hass, self.user_input
                )
                if schema:
                    return self._show_extras(schema)

                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={"name": user_input[CONF_NAME]},
                    options=user_input,
                )
            else:
                self._errors["base"] = "invalid_template"

        schema = energidataservice_config_option_info_schema(self.user_input)
        return self.async_show_form(
            step_id="region",
            data_schema=vol.Schema(schema),
            errors=self._errors,
            description_placeholders={
                "name": self.user_input[CONF_NAME],
                "country": self.user_input[CONF_COUNTRY],
                "github_url": GITHUB_URL,
                "dk_netoperators": DK_NETOPERATORS,
            },
        )

    async def async_step_enable_extras(
        self, user_input: Any | None = None
    ) -> FlowResult:
        """Handle step 3, should we enable extras."""
        self._errors = {}

        if user_input is not None:
            self.user_input.update(user_input)
            if user_input.get(CONF_ENABLE_FORECAST):
                return await self.async_step_forecast_credentials()
            return await self._finish_extras()

        schema = await energidataservice_config_option_extras(
            self.hass, self.user_input
        )
        return self._show_extras(schema)

    def _show_extras(self, schema: dict) -> FlowResult:
        """Show the options available in the selected region."""
        return self.async_show_form(
            step_id="enable_extras",
            data_schema=vol.Schema(schema),
            errors=self._errors,
            description_placeholders={
                "name": self.user_input[CONF_NAME],
                "country": self.user_input[CONF_COUNTRY],
                "github_url": GITHUB_URL,
                "dk_netoperators": DK_NETOPERATORS,
            },
        )

    async def async_step_forecast_credentials(
        self, user_input: Any | None = None
    ) -> FlowResult:
        """Handle credentials for the selected forecast connector."""
        if user_input is not None:
            self.user_input.update(user_input)
            validation = await _validate_forecast_credentials(
                self.hass, self.user_input
            )
            if validation != "ok":
                self._errors = {
                    "base": (
                        "invalid_forecast_credentials"
                        if validation == "invalid"
                        else "cannot_connect"
                    )
                }
                form = await _forecast_credentials(self.hass, self.user_input)
                if form:
                    return self.async_show_form(errors=self._errors, **form)
        elif form := await _forecast_credentials(self.hass, self.user_input):
            return self.async_show_form(errors=self._errors, **form)

        return await self._finish_extras()

    async def _finish_extras(self) -> FlowResult:
        """Show tariff settings or save the configuration."""
        if self.user_input.get(CONF_ENABLE_TARIFFS):
            return await self.async_step_tariff_settings()

        return self.async_create_entry(
            title=self.user_input[CONF_NAME],
            data={"name": self.user_input[CONF_NAME]},
            options=self.user_input,
        )

    async def async_step_tariff_settings(
        self, user_input: Any | None = None
    ) -> FlowResult:
        """Handle Eloverblik credentials."""
        self._errors = {}

        if user_input is not None:
            user_input = {**user_input, **self.user_input}
            self.user_input = user_input

            return self.async_create_entry(
                title=user_input[CONF_NAME],
                data={"name": user_input[CONF_NAME]},
                options=user_input,
            )

        creds = await energidataservice_config_option_tariff_settings(
            self.hass, self.user_input
        )
        return self.async_show_form(
            step_id="tariff_settings",
            data_schema=vol.Schema(creds),
            errors=self._errors,
            description_placeholders={
                "name": self.user_input[CONF_NAME],
                "country": self.user_input[CONF_COUNTRY],
                "github_url": GITHUB_URL,
                "dk_netoperators": DK_NETOPERATORS,
            },
        )

    async def async_step_import(
        self,
        user_input: Any | None,  # pylint: disable=unused-argument
    ) -> Any:
        """Import a config entry.

        Special type of import, we're not actually going to store any data.
        Instead, we're going to rely on the values that are in config file.
        """
        return self.async_create_entry(
            title="Imported from configuration.yaml", data={}
        )


async def _validate_template(hass: HomeAssistant, user_template: Any) -> bool:
    """Validate template to eliminate most user errors."""
    try:

        def faker():
            def inner(*_, **__):
                return dt_utils.now()

            return pass_context(inner)

        _LOGGER.debug("Template:")
        _LOGGER.debug(user_template)
        user_template = Template(user_template, hass).async_render(
            now=faker(),
            current_tariff=0,
            current_price=0,
            el_afgift=0,
            chargeowner_tariff=0,
        )
        return bool(isinstance(user_template, float))
    except Exception as err:  # pylint: disable=broad-except
        _LOGGER.error(err)

    return False
