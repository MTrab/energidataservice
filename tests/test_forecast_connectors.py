"""Regression tests for forecast discovery, selection and configuration."""

from __future__ import annotations

import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from zoneinfo import ZoneInfo

import pytest
from homeassistant.const import CONF_API_KEY, CONF_EMAIL, CONF_NAME

from custom_components.energidataservice import api, config_flow, forecasts
from custom_components.energidataservice.const import (
    CONF_AREA,
    CONF_COUNTRY,
    CONF_ENABLE_FORECAST,
    CONF_ENABLE_TARIFFS,
    CONF_FORECAST_PROVIDER,
    CONF_SPOTFORECAST_API_KEY,
    CONF_TARIFF_CHARGE_OWNER,
)
from custom_components.energidataservice.forecasts import carnot, spotforecast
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


@pytest.mark.asyncio
@pytest.mark.parametrize(("region", "options_flow"), [("FI", False), ("DK1", True)])
async def test_spotforecast_credentials(hass, monkeypatch, region, options_flow):
    """Discover Spotforecast and validate its API key in both flows."""
    options = {
        CONF_NAME: "Test sensor",
        CONF_COUNTRY: "Finland" if region == "FI" else "Denmark",
        CONF_AREA: region,
        CONF_API_KEY: "existing-carnot-key",
        CONF_EMAIL: "existing-carnot-email",
    }
    response = SimpleNamespace(status=401)
    context = AsyncMock()
    context.__aenter__.return_value = response
    client = SimpleNamespace(get=Mock(return_value=context))
    monkeypatch.setattr(
        spotforecast, "async_get_clientsession", Mock(return_value=client)
    )
    monkeypatch.setattr(TariffHandler, "get_chargeowners", AsyncMock(return_value=[]))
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

    extras = await flow.async_step_enable_extras()
    selections = {CONF_ENABLE_FORECAST: True}
    if region == "DK1":
        assert extras["data_schema"]({})[CONF_FORECAST_PROVIDER] == "carnot"
        selections[CONF_FORECAST_PROVIDER] = "spotforecast"
    else:
        assert CONF_FORECAST_PROVIDER not in extras["data_schema"].schema
    result = await flow.async_step_enable_extras(extras["data_schema"](selections))
    assert result["step_id"] == "forecast_credentials"
    assert result["description_placeholders"]["provider"] == "Spotforecast.eu"
    [field] = result["data_schema"].schema
    assert field == CONF_SPOTFORECAST_API_KEY
    assert result["data_schema"].schema[field] is str
    result = await flow.async_step_forecast_credentials(
        {CONF_SPOTFORECAST_API_KEY: "rejected-key"}
    )
    assert result["errors"] == {"base": "invalid_forecast_credentials"}

    response.status = 429
    result = await flow.async_step_forecast_credentials(
        {CONF_SPOTFORECAST_API_KEY: "test-key"}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    response.status = 200
    result = await flow.async_step_forecast_credentials(
        {CONF_SPOTFORECAST_API_KEY: "test-key"}
    )
    assert result["type"] == "create_entry"
    settings = result["data" if options_flow else "options"]
    assert settings[CONF_FORECAST_PROVIDER] == "spotforecast"
    assert settings[CONF_SPOTFORECAST_API_KEY] == "test-key"
    assert settings[CONF_API_KEY] == "existing-carnot-key"
    request = client.get.call_args.kwargs
    assert request["headers"] == {"X-API-Key": "test-key"}
    assert request["params"]["zone"] == region
    assert request["params"]["horizon"] == 1


@pytest.mark.asyncio
async def test_spotforecast_refresh_coalesces_and_retains_cache(hass, monkeypatch):
    """Fetch once during concurrent updates and keep good data after a timeout."""
    started = asyncio.Event()
    release = asyncio.Event()
    tz = ZoneInfo("Europe/Copenhagen")

    async def get_json():
        started.set()
        await release.wait()
        return {
            "unit": "EUR/MWh",
            "resolution": "PT60M",
            "points": [
                {"origin": "market", "start": "2026-10-24T23:00:00Z", "value": 44},
                {"origin": "forecast", "start": "2026-10-25T00:00:00Z", "value": -12.5},
                {"origin": "forecast", "start": "2026-10-25T01:00:00Z", "value": 3.2},
            ],
        }

    response = SimpleNamespace(status=200, json=get_json)
    context = AsyncMock()
    context.__aenter__.return_value = response
    client = SimpleNamespace(get=Mock(return_value=context))
    monkeypatch.setattr(api, "async_get_clientsession", Mock(return_value=client))
    monkeypatch.setattr(api.Connectors, "load_connectors", AsyncMock())
    monkeypatch.setattr(api.Tariff, "load_modules", AsyncMock())
    monkeypatch.setattr(api.dt_util, "get_default_time_zone", lambda: tz)
    monkeypatch.setattr(
        api.dt_util, "now", lambda tz: datetime(2026, 10, 23, 12, tzinfo=tz)
    )
    entry = SimpleNamespace(
        entry_id="test",
        options={
            CONF_AREA: "DK2",
            CONF_ENABLE_FORECAST: True,
            CONF_FORECAST_PROVIDER: "spotforecast",
            CONF_SPOTFORECAST_API_KEY: "test-key",
        },
        data={},
    )
    connector = api.APIConnector(hass, entry, 0, 0, "test")
    await connector.initialize()
    connector._tomorrow_valid = True
    assert connector.forecast_source == "Spotforecast.eu"
    assert connector.predictions_currency == "EUR"

    async with asyncio.TaskGroup() as task_group:
        task_group.create_task(connector.update_forecast())
        await asyncio.wait_for(started.wait(), timeout=5)
        try:
            await asyncio.wait_for(connector.update_forecast(), timeout=5)
        finally:
            release.set()

    client.get.assert_called_once()
    request = client.get.call_args.kwargs
    assert request["params"]["horizon"] == 7
    assert request["params"]["unit"] == "EUR/MWh"
    assert request["params"]["resolution"] == "PT60M"
    assert request["timeout"].total == 30
    assert request["allow_redirects"] is False
    forecasts = connector.api_predictions
    assert [point.price for point in forecasts] == [-12.5, 3.2]
    assert [point.time.isoformat() for point in forecasts] == [
        "2026-10-25T02:00:00+02:00",
        "2026-10-25T02:00:00+01:00",
    ]

    context.__aenter__.side_effect = TimeoutError
    await connector.update_forecast()
    assert connector.api_predictions is forecasts

    context.__aenter__.side_effect = None
    response.json = AsyncMock(
        return_value={"unit": "ct/kWh", "resolution": "PT60M", "points": []}
    )
    await connector.update_forecast()
    assert connector.api_predictions is forecasts
