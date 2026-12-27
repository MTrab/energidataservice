"""Regression tests: Carnot credential validation."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest


class _FakeResponse:
    def __init__(self, status, payload=None):
        self.status = status
        self._payload = payload or {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def json(self):
        return self._payload


class _FakeSession:
    def __init__(self, status=None, error=None):
        self._status = status
        self._error = error

    def get(self, url, headers=None, timeout=None):
        if self._error is not None:
            raise self._error
        return _FakeResponse(self._status)


@pytest.mark.asyncio
async def test_carnot_credential_validation(monkeypatch) -> None:
    """Validator distinguishes accepted, rejected and unavailable."""
    from custom_components.energidataservice.forecasts import carnot

    options = {"email": "user@example.com", "api_key": "key"}
    for status, expected in ((200, "ok"), (401, "invalid"), (503, "unavailable")):
        monkeypatch.setattr(
            carnot, "async_get_clientsession", lambda hass, s=status: _FakeSession(s)
        )
        assert await carnot.async_validate_credentials(None, "DK1", options) == expected
    monkeypatch.setattr(
        carnot,
        "async_get_clientsession",
        lambda hass: _FakeSession(error=TimeoutError()),
    )
    assert (
        await carnot.async_validate_credentials(None, "DK1", options) == "unavailable"
    )


@pytest.mark.asyncio
async def test_carnot_missing_predictions_warns(caplog) -> None:
    """A 200 response without predictions returns None with a warning."""
    from custom_components.energidataservice.forecasts import carnot

    class _Session:
        def get(self, url, headers=None, timeout=None):
            return _FakeResponse(200, {})

    connector = carnot.Connector(
        SimpleNamespace(region="DK1"),
        _Session(),
        None,
        {"email": "user@example.com", "api_key": "key"},
        "test",
    )
    with caplog.at_level(logging.WARNING, logger=carnot.__name__):
        assert await connector.async_get_forecast() is None
    assert "no predictions" in caplog.text
