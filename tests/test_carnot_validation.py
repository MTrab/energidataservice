"""Regression tests: Carnot credential validation."""

from __future__ import annotations

import pytest


class _FakeResponse:
    def __init__(self, status):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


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
    assert await carnot.async_validate_credentials(None, "DK1", options) == "unavailable"
