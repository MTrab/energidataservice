"""Regression tests for forecast discovery, selection and configuration."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.const import CONF_API_KEY, CONF_EMAIL, CONF_NAME
from voluptuous import Invalid

from custom_components.energidataservice import api, config_flow, forecasts
from custom_components.energidataservice.const import (
    CONF_AREA,
    CONF_COUNTRY,
    CONF_ENABLE_FORECAST,
    CONF_ENABLE_TARIFFS,
    CONF_FORECAST_PROVIDER,
    CONF_TARIFF_CHARGE_OWNER,
)
from custom_components.energidataservice.forecasts import carnot
from custom_components.energidataservice.utils.tariffhandler import TariffHandler


@pytest.fixture
def hass():
    """Provide an executor for discovering forecast connectors."""
    return SimpleNamespace(
        async_add_executor_job=asyncio.to_thread,
        config_entries=SimpleNamespace(),
    )


@pytest.fixture
def providers(monkeypatch, tmp_path):
    """Expose Carnot, a public forecast, and an unrelated directory."""
    for name in ("carnot", "public_forecast", "test.disabled"):
        package = tmp_path / name
        package.mkdir()
        (package / "__init__.py").touch()
    (tmp_path / "unrelated").mkdir()
    public = SimpleNamespace(
        REGIONS=["DK1"],
        SOURCE_NAME="Public Forecast",
        DEFAULT_CURRENCY="EUR",
        Connector=Mock(return_value=SimpleNamespace(async_get_forecast=AsyncMock())),
    )
    modules = {".carnot": carnot, ".public_forecast": public}
    monkeypatch.setattr(forecasts, "__file__", str(tmp_path / "__init__.py"))
    monkeypatch.setattr(forecasts, "import_module", lambda name, package: modules[name])
    return public


@pytest.mark.asyncio
async def test_discovery_filters_by_region_without_duplicates(hass, providers):
    """Repeated and concurrent discovery must not add duplicate providers."""
    loader = forecasts.Forecast(hass)
    await asyncio.gather(loader.load_modules(), loader.load_modules())

    assert loader.get_connectors("DK1") == {
        "carnot": carnot,
        "public_forecast": providers,
    }
    assert loader.get_connectors("DK2") == {"carnot": carnot}
    assert loader.get_connectors("SE1") == {}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("forecast_options", "source"),
    [
        ({CONF_ENABLE_FORECAST: True}, "Carnot"),
        (
            {CONF_ENABLE_FORECAST: True, CONF_FORECAST_PROVIDER: "public_forecast"},
            "Public Forecast",
        ),
        ({CONF_ENABLE_FORECAST: True, CONF_FORECAST_PROVIDER: "unavailable"}, None),
        (
            {CONF_ENABLE_FORECAST: False, CONF_FORECAST_PROVIDER: "public_forecast"},
            None,
        ),
    ],
)
async def test_api_uses_selected_provider(
    hass, providers, monkeypatch, forecast_options, source
):
    """Legacy entries use Carnot and an explicitly unavailable source stays inactive."""
    monkeypatch.setattr(api, "async_get_clientsession", Mock())
    monkeypatch.setattr(api.Connectors, "load_connectors", AsyncMock())
    monkeypatch.setattr(api.Tariff, "load_modules", AsyncMock())
    options = {
        CONF_AREA: "DK1",
        CONF_EMAIL: "test-user",
        CONF_API_KEY: "test-key",
        **forecast_options,
    }
    entry = SimpleNamespace(entry_id="test", options=options, data={})
    connector = api.APIConnector(hass, entry, 0, 0, "test")
    await connector.initialize()

    assert connector.forecast_source == source
    assert connector.forecast == (source is not None)
    if source == "Carnot":
        assert isinstance(connector._forecast_connector, carnot.Connector)
        assert connector.predictions_currency == "DKK"
    elif source == "Public Forecast":
        await connector.update_forecast()
        providers.Connector.return_value.async_get_forecast.assert_awaited_once_with()
        assert connector.predictions_currency == "EUR"
    else:
        await connector.update_forecast()
        providers.Connector.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("options_flow", [False, True])
async def test_forecast_selection_and_credentials(
    hass, providers, monkeypatch, options_flow
):
    """Both flows offer region providers and ask for credentials only for Carnot."""
    options = {
        CONF_NAME: "Test sensor",
        CONF_AREA: "DK1",
        CONF_COUNTRY: "Denmark",
        CONF_ENABLE_FORECAST: True,
        CONF_EMAIL: "existing-user",
        CONF_API_KEY: "existing-key",
    }
    monkeypatch.setattr(
        TariffHandler, "get_chargeowners", AsyncMock(return_value=["Test operator"])
    )
    monkeypatch.setattr(
        carnot, "async_validate_credentials", AsyncMock(return_value="ok")
    )
    schedule = Mock()
    monkeypatch.setattr(config_flow, "async_call_later", schedule)

    def make_flow():
        if options_flow:
            entry = SimpleNamespace(
                options=options, data={CONF_NAME: options[CONF_NAME]}
            )
            hass.config_entries.async_get_known_entry = Mock(return_value=entry)
            flow = config_flow.EnergidataserviceOptionsFlowHandler(entry)
            flow.handler = "test"
        else:
            flow = config_flow.EnergidataserviceConfigFlow()
            flow.user_input = dict(options)
        flow.hass = hass
        return flow

    flow = make_flow()
    extras = await flow.async_step_enable_extras()
    schema = extras["data_schema"]
    assert schema({})[CONF_FORECAST_PROVIDER] == "carnot"
    with pytest.raises(Invalid):
        schema({CONF_FORECAST_PROVIDER: ["carnot", "public_forecast"]})
    single_region = await config_flow.energidataservice_config_option_extras(
        hass, {**options, CONF_AREA: "DK2"}
    )
    assert CONF_ENABLE_FORECAST in single_region
    assert CONF_FORECAST_PROVIDER not in single_region
    unsupported_region = await config_flow.energidataservice_config_option_extras(
        hass, {**options, CONF_AREA: "SE1"}
    )
    assert CONF_ENABLE_FORECAST not in unsupported_region

    result = await flow.async_step_enable_extras(schema({CONF_ENABLE_TARIFFS: True}))
    assert result["step_id"] == "forecast_credentials"
    assert result["description_placeholders"]["provider"] == "Carnot"
    credentials = result["data_schema"]({})
    assert credentials == {CONF_EMAIL: "existing-user", CONF_API_KEY: "existing-key"}
    result = await flow.async_step_forecast_credentials(credentials)
    assert result["step_id"] == "tariff_settings"
    result = await flow.async_step_tariff_settings(
        {CONF_TARIFF_CHARGE_OWNER: "Test operator"}
    )
    settings = result["data" if options_flow else "options"]
    assert settings[CONF_TARIFF_CHARGE_OWNER] == "Test operator"
    assert settings[CONF_FORECAST_PROVIDER] == "carnot"

    flow = make_flow()
    result = await flow.async_step_enable_extras(
        schema({CONF_FORECAST_PROVIDER: "public_forecast"})
    )
    settings = result["data" if options_flow else "options"]
    assert settings[CONF_FORECAST_PROVIDER] == "public_forecast"
    assert settings[CONF_ENABLE_FORECAST]

    flow = make_flow()
    result = await flow.async_step_enable_extras(schema({CONF_ENABLE_FORECAST: False}))
    settings = result["data" if options_flow else "options"]
    assert not settings[CONF_ENABLE_FORECAST]
    assert schedule.call_count == (3 if options_flow else 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("options_flow", [False, True])
async def test_forecast_credentials_validation_errors_and_retry(
    hass, providers, monkeypatch, options_flow
):
    """Both flows reject bad credentials, report outages, then accept a retry."""
    options = {
        CONF_NAME: "Test sensor",
        CONF_AREA: "DK1",
        CONF_COUNTRY: "Denmark",
        CONF_ENABLE_FORECAST: True,
        CONF_FORECAST_PROVIDER: "carnot",
        CONF_EMAIL: "existing-user",
        CONF_API_KEY: "existing-key",
    }
    validator = AsyncMock(side_effect=["invalid", "unavailable", "ok"])
    monkeypatch.setattr(carnot, "async_validate_credentials", validator)
    monkeypatch.setattr(config_flow, "async_call_later", Mock())

    if options_flow:
        entry = SimpleNamespace(options=options, data={CONF_NAME: options[CONF_NAME]})
        hass.config_entries.async_get_known_entry = Mock(return_value=entry)
        flow = config_flow.EnergidataserviceOptionsFlowHandler(entry)
        flow.handler = "test"
    else:
        flow = config_flow.EnergidataserviceConfigFlow()
        flow.user_input = dict(options)
    flow.hass = hass

    credentials = {CONF_EMAIL: "user@example.com", CONF_API_KEY: "wrong-key"}
    result = await flow.async_step_forecast_credentials(credentials)
    assert result["step_id"] == "forecast_credentials"
    assert result["errors"] == {"base": "invalid_forecast_credentials"}

    result = await flow.async_step_forecast_credentials(credentials)
    assert result["step_id"] == "forecast_credentials"
    assert result["errors"] == {"base": "cannot_connect"}

    result = await flow.async_step_forecast_credentials(
        {CONF_EMAIL: "user@example.com", CONF_API_KEY: "right-key"}
    )
    assert result["type"] == "create_entry"
    settings = result["data"] if options_flow else result["options"]
    assert settings[CONF_API_KEY] == "right-key"
    assert validator.await_count == 3
