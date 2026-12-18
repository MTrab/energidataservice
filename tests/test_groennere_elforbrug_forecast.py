"""Tests for the Grønnere Elforbrug forecast connector."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from zoneinfo import ZoneInfo

import pytest

from custom_components.energidataservice.forecasts.groennere_elforbrug import (
    BASE_URL,
    REQUEST_TIMEOUT,
    Connector,
)


@pytest.fixture
def response():
    """Provide the shared client with a mocked HTTP response."""
    request = AsyncMock()
    result = AsyncMock()
    result.raise_for_status = Mock()
    request.__aenter__.return_value = result
    return SimpleNamespace(get=Mock(return_value=request)), request, result


@pytest.mark.asyncio
@pytest.mark.parametrize(("region", "price"), [("DK1", -30.5), ("DK2", 25.0)])
async def test_forecast_region_currency_and_time(response, region, price):
    """Use the selected area's EUR/MWh prices and convert UTC to local time."""
    client, request, result = response
    result.json.return_value = {
        "Forecast created": "2026-10-24T12:00:00",
        "DK1": [{"Time": "2026-10-25T01:00:00", "Price": -30.5}],
        "DK2": [{"Time": "2026-10-25T01:00:00", "Price": 25.0}],
    }
    tz = ZoneInfo("Europe/Copenhagen")
    connector = Connector(
        SimpleNamespace(region=region), client, tz, {"api_key": "test-key"}, "test"
    )

    (prediction,) = await connector.async_get_forecast()

    assert prediction.price == price
    assert prediction.time.astimezone(UTC) == datetime(2026, 10, 25, 1, tzinfo=UTC)
    assert prediction.time.tzinfo == tz
    assert prediction.time.hour == 2
    assert prediction.time.fold == 1
    client.get.assert_called_once_with(
        BASE_URL,
        headers={"User-Agent": "HomeAssistant/Energidataservice/test"},
        timeout=REQUEST_TIMEOUT,
    )
    result.raise_for_status.assert_called_once()
    result.json.assert_awaited_once_with(content_type=None)
    request.__aexit__.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {"DK2": [{"Time": "2026-10-25T01:00:00", "Price": 25.0}]},
        {"DK1": [{"Time": "invalid", "Price": 25.0}]},
    ],
)
async def test_invalid_forecast(response, payload):
    """An incomplete or invalid feed must not take spot prices offline."""
    client, request, result = response
    result.json.return_value = payload
    connector = Connector(SimpleNamespace(region="DK1"), client, UTC, {}, "test")

    assert await connector.async_get_forecast() is None
    request.__aexit__.assert_awaited_once()
