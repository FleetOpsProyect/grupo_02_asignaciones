"""Pruebas del proveedor de tokens de Cognito (USER_PASSWORD_AUTH)."""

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


def _provider(**overrides: Any) -> CognitoM2MTokenProvider:
    defaults: dict[str, Any] = {
        "idp_url": "https://cognito-idp.us-east-1.amazonaws.com/",
        "client_id": "client-1",
        "username": "admin1",
        "password": "secret-1",
        "timeout_seconds": 1.0,
    }
    defaults.update(overrides)
    return CognitoM2MTokenProvider(**defaults)


def test_fetches_and_caches_the_id_token(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    def fake_post(
        url: str, json: dict[str, Any], headers: dict[str, str], timeout: float
    ) -> _FakeResponse:
        calls.append({"url": url, "json": json, "headers": headers})
        return _FakeResponse({"AuthenticationResult": {"IdToken": "id-tok-1", "ExpiresIn": 3600}})

    monkeypatch.setattr(requests, "post", fake_post)
    provider = _provider()

    first = provider.get_token()
    second = provider.get_token()

    assert first == "id-tok-1"
    assert second == "id-tok-1"
    assert len(calls) == 1
    assert calls[0]["url"] == "https://cognito-idp.us-east-1.amazonaws.com/"
    assert calls[0]["headers"]["X-Amz-Target"] == "AWSCognitoIdentityProviderService.InitiateAuth"
    assert calls[0]["json"] == {
        "AuthFlow": "USER_PASSWORD_AUTH",
        "ClientId": "client-1",
        "AuthParameters": {"USERNAME": "admin1", "PASSWORD": "secret-1"},
    }


def test_requests_a_new_token_once_the_cached_one_expired(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = iter(
        [
            _FakeResponse({"AuthenticationResult": {"IdToken": "id-tok-1", "ExpiresIn": 0}}),
            _FakeResponse({"AuthenticationResult": {"IdToken": "id-tok-2", "ExpiresIn": 3600}}),
        ]
    )

    def fake_post(*_args: object, **_kwargs: object) -> _FakeResponse:
        return next(responses)

    monkeypatch.setattr(requests, "post", fake_post)
    provider = _provider()

    assert provider.get_token() == "id-tok-1"
    assert provider.get_token() == "id-tok-2"


def test_raises_when_cognito_does_not_respond(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_post(*_args: object, **_kwargs: object) -> _FakeResponse:
        raise requests.ConnectionError("no se pudo conectar")

    monkeypatch.setattr(requests, "post", fake_post)
    provider = _provider()

    with pytest.raises(ExternalServiceUnavailableError):
        provider.get_token()


def test_raises_when_cognito_rejects_the_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_post(*_args: object, **_kwargs: object) -> _FakeResponse:
        return _FakeResponse({"__type": "NotAuthorizedException"}, status_code=400)

    monkeypatch.setattr(requests, "post", fake_post)
    provider = _provider(password="clave-incorrecta")

    with pytest.raises(ExternalServiceUnavailableError):
        provider.get_token()


def test_raises_when_cognito_returns_a_challenge_instead_of_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_post(*_args: object, **_kwargs: object) -> _FakeResponse:
        return _FakeResponse({"ChallengeName": "NEW_PASSWORD_REQUIRED", "ChallengeParameters": {}})

    monkeypatch.setattr(requests, "post", fake_post)
    provider = _provider()

    with pytest.raises(ExternalServiceUnavailableError, match="NEW_PASSWORD_REQUIRED"):
        provider.get_token()


def test_raises_when_the_response_is_missing_the_id_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_post(*_args: object, **_kwargs: object) -> _FakeResponse:
        return _FakeResponse({"AuthenticationResult": {"ExpiresIn": 3600}})

    monkeypatch.setattr(requests, "post", fake_post)
    provider = _provider()

    with pytest.raises(ExternalServiceUnavailableError):
        provider.get_token()
