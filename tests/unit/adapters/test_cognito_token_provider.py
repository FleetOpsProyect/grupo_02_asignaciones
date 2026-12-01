"""Pruebas del proveedor de tokens M2M de Cognito."""

from __future__ import annotations

from typing import Any

import pytest
import requests

from assignments.adapters.outbound.auth.cognito_token_provider import CognitoM2MTokenProvider
from assignments.application.errors import ExternalServiceUnavailableError


class _FakeResponse:
    def __init__(self, payload: Any, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"status {self.status_code}")

    def json(self) -> Any:
        return self._payload


def test_fetches_and_caches_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    def fake_post(
        url: str, data: dict[str, str], auth: tuple[str, str], timeout: float
    ) -> _FakeResponse:
        calls.append({"url": url, "data": data, "auth": auth})
        return _FakeResponse({"access_token": "tok-1", "expires_in": 3600})

    monkeypatch.setattr(requests, "post", fake_post)
    provider = CognitoM2MTokenProvider(
        token_url="https://auth.example.com/oauth2/token",
        client_id="client-1",
        client_secret="secret-1",
        scope="fleetops-api/read",
        timeout_seconds=1.0,
    )

    first = provider.get_token()
    second = provider.get_token()

    assert first == "tok-1"
    assert second == "tok-1"
    assert len(calls) == 1
    assert calls[0]["url"] == "https://auth.example.com/oauth2/token"
    assert calls[0]["auth"] == ("client-1", "secret-1")
    assert calls[0]["data"] == {"grant_type": "client_credentials", "scope": "fleetops-api/read"}


def test_omits_scope_from_the_request_when_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []

    def fake_post(
        url: str, data: dict[str, str], auth: tuple[str, str], timeout: float
    ) -> _FakeResponse:
        calls.append({"data": data})
        return _FakeResponse({"access_token": "tok-1", "expires_in": 3600})

    monkeypatch.setattr(requests, "post", fake_post)
    provider = CognitoM2MTokenProvider(
        token_url="https://auth.example.com/oauth2/token",
        client_id="client-1",
        client_secret="secret-1",
        scope=None,
        timeout_seconds=1.0,
    )

    provider.get_token()

    assert calls[0]["data"] == {"grant_type": "client_credentials"}


def test_requests_a_new_token_once_the_cached_one_expired(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = iter(
        [
            _FakeResponse({"access_token": "tok-1", "expires_in": 0}),
            _FakeResponse({"access_token": "tok-2", "expires_in": 3600}),
        ]
    )

    def fake_post(*_args: object, **_kwargs: object) -> _FakeResponse:
        return next(responses)

    monkeypatch.setattr(requests, "post", fake_post)
    provider = CognitoM2MTokenProvider(
        token_url="https://auth.example.com/oauth2/token",
        client_id="client-1",
        client_secret="secret-1",
        scope=None,
        timeout_seconds=1.0,
    )

    assert provider.get_token() == "tok-1"
    assert provider.get_token() == "tok-2"


def test_raises_when_the_token_endpoint_does_not_respond(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_post(*_args: object, **_kwargs: object) -> _FakeResponse:
        raise requests.ConnectionError("no se pudo conectar")

    monkeypatch.setattr(requests, "post", fake_post)
    provider = CognitoM2MTokenProvider(
        token_url="https://auth.example.com/oauth2/token",
        client_id="client-1",
        client_secret="secret-1",
        scope=None,
        timeout_seconds=1.0,
    )

    with pytest.raises(ExternalServiceUnavailableError):
        provider.get_token()


def test_raises_when_the_token_endpoint_rejects_the_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_post(*_args: object, **_kwargs: object) -> _FakeResponse:
        return _FakeResponse({"message": "Unauthorized"}, status_code=401)

    monkeypatch.setattr(requests, "post", fake_post)
    provider = CognitoM2MTokenProvider(
        token_url="https://auth.example.com/oauth2/token",
        client_id="client-1",
        client_secret="bad-secret",
        scope=None,
        timeout_seconds=1.0,
    )

    with pytest.raises(ExternalServiceUnavailableError):
        provider.get_token()


def test_raises_when_the_response_is_missing_the_access_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_post(*_args: object, **_kwargs: object) -> _FakeResponse:
        return _FakeResponse({"expires_in": 3600})

    monkeypatch.setattr(requests, "post", fake_post)
    provider = CognitoM2MTokenProvider(
        token_url="https://auth.example.com/oauth2/token",
        client_id="client-1",
        client_secret="secret-1",
        scope=None,
        timeout_seconds=1.0,
    )

    with pytest.raises(ExternalServiceUnavailableError):
        provider.get_token()
