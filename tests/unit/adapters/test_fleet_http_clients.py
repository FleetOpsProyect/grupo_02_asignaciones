"""Pruebas de los clientes HTTP a Vehiculos y Conductores."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
import requests

from assignments.adapters.outbound.http_clients import StubVehicleDirectory, UnconfiguredDirectory
from assignments.adapters.outbound.http_clients.drivers_client import HttpDriverDirectory
from assignments.adapters.outbound.http_clients.vehicles_client import HttpVehicleDirectory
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


def test_driver_directory_find_email_returns_the_drivers_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_get(url: str, headers: dict[str, str], timeout: float) -> _FakeResponse:
        captured["url"] = url
        captured["headers"] = headers
        return _FakeResponse({"id": "drv-1", "email": "carlos.perez@correo.com"})

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpDriverDirectory("http://conductores.local", timeout_seconds=1.0)

    email = directory.find_email("drv-1")

    assert email == "carlos.perez@correo.com"
    assert captured["url"] == "http://conductores.local/drivers/drv-1"
    assert captured["headers"] == {}


def test_driver_directory_find_email_returns_none_when_the_driver_does_not_exist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_get(*_args: object, **_kwargs: object) -> _FakeResponse:
        return _FakeResponse({"code": "DRIVER_NOT_FOUND"}, status_code=404)

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpDriverDirectory("http://conductores.local", timeout_seconds=1.0)

    assert directory.find_email("drv-missing") is None


def test_driver_directory_find_email_raises_when_the_request_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_get(*_args: object, **_kwargs: object) -> _FakeResponse:
        raise requests.ConnectionError("no se pudo conectar")

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpDriverDirectory("http://conductores.local", timeout_seconds=1.0)

    with pytest.raises(ExternalServiceUnavailableError):
        directory.find_email("drv-1")


def test_vehicle_directory_extracts_ids_from_a_successful_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_get(
        url: str, params: dict[str, str], headers: dict[str, str], timeout: float
    ) -> _FakeResponse:
        captured["url"] = url
        captured["params"] = params
        captured["headers"] = headers
        return _FakeResponse(
            {
                "content": [{"vehicle_id": "veh-1"}, {"id": "veh-2"}],
                "page": 0,
                "size": 20,
                "total": 2,
                "summary": {"ACTIVE": 2},
            }
        )

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpVehicleDirectory("http://vehiculos.local", timeout_seconds=1.0)

    ids = directory.find_active("PICKUP_TRUCK", date(2026, 3, 1))

    assert ids == ["veh-1", "veh-2"]
    assert captured["url"] == "http://vehiculos.local/vehicles"
    assert captured["params"] == {
        "status": "ACTIVE",
        "type": "PICKUP_TRUCK",
        "valid_until": "2026-03-01",
        "size": "100",
        "page": "0",
    }
    assert captured["headers"] == {}


def test_vehicle_directory_follows_pagination_until_a_short_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pages = [
        {"content": [{"id": f"veh-{i}"} for i in range(100)]},
        {"content": [{"id": f"veh-{i}"} for i in range(100, 150)]},
    ]
    requested_pages: list[str] = []

    def fake_get(
        url: str, params: dict[str, str], headers: dict[str, str], timeout: float
    ) -> _FakeResponse:
        requested_pages.append(params["page"])
        return _FakeResponse(pages[int(params["page"])])

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpVehicleDirectory("http://vehiculos.local", timeout_seconds=1.0)

    ids = directory.find_active("PICKUP_TRUCK", date(2026, 3, 1))

    assert requested_pages == ["0", "1"]
    assert len(ids) == 150
    assert ids[0] == "veh-0"
    assert ids[-1] == "veh-149"


def test_vehicle_directory_sends_an_api_key_header_when_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_get(
        url: str, params: dict[str, str], headers: dict[str, str], timeout: float
    ) -> _FakeResponse:
        captured["headers"] = headers
        return _FakeResponse({"content": []})

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpVehicleDirectory(
        "http://3.128.89.205:8085",
        timeout_seconds=1.0,
        api_key="fake-api-key-123",
    )

    directory.find_active("PICKUP_TRUCK", date(2026, 3, 1))

    assert captured["headers"] == {"X-Api-Key": "fake-api-key-123"}


def test_driver_directory_extracts_ids_from_a_successful_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_get(
        url: str, params: dict[str, str], headers: dict[str, str], timeout: float
    ) -> _FakeResponse:
        captured["url"] = url
        captured["params"] = params
        captured["headers"] = headers
        return _FakeResponse(
            {
                "content": [{"id": "drv-1"}],
                "total": 1,
                "truncated": False,
            }
        )

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpDriverDirectory("http://conductores.local", timeout_seconds=1.0)

    ids = directory.find_active(date(2026, 3, 1))

    assert ids == ["drv-1"]
    assert captured["url"] == "http://conductores.local/drivers"
    assert captured["params"] == {
        "status": "ACTIVE",
        "valid_until": "2026-03-01",
    }
    assert captured["headers"] == {}


class _FakeTokenProvider:
    def __init__(self, token: str) -> None:
        self._token = token

    def get_token(self) -> str:
        return self._token


def test_vehicle_directory_sends_a_bearer_token_when_a_token_provider_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_get(
        url: str, params: dict[str, str], headers: dict[str, str], timeout: float
    ) -> _FakeResponse:
        captured["headers"] = headers
        return _FakeResponse({"content": []})

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpVehicleDirectory(
        "http://vehiculos.local",
        timeout_seconds=1.0,
        token_provider=_FakeTokenProvider("tok-abc"),
    )

    directory.find_active("VAN", date(2026, 3, 1))

    assert captured["headers"] == {"Authorization": "Bearer tok-abc"}


def test_driver_directory_sends_a_bearer_token_when_a_token_provider_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_get(
        url: str, params: dict[str, str], headers: dict[str, str], timeout: float
    ) -> _FakeResponse:
        captured["headers"] = headers
        return _FakeResponse({"content": []})

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpDriverDirectory(
        "http://conductores.local",
        timeout_seconds=1.0,
        token_provider=_FakeTokenProvider("tok-xyz"),
    )

    directory.find_active(date(2026, 3, 1))

    assert captured["headers"] == {"Authorization": "Bearer tok-xyz"}


def test_vehicle_directory_raises_when_the_request_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(*_args: object, **_kwargs: object) -> _FakeResponse:
        raise requests.ConnectionError("no se pudo conectar")

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpVehicleDirectory("http://vehiculos.local", timeout_seconds=1.0)

    with pytest.raises(ExternalServiceUnavailableError):
        directory.find_active("PICKUP_TRUCK", date(2026, 3, 1))


def test_vehicle_directory_raises_when_the_response_is_not_2xx(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_get(*_args: object, **_kwargs: object) -> _FakeResponse:
        return _FakeResponse({"content": []}, status_code=500)

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpVehicleDirectory("http://vehiculos.local", timeout_seconds=1.0)

    with pytest.raises(ExternalServiceUnavailableError):
        directory.find_active("PICKUP_TRUCK", date(2026, 3, 1))


def test_vehicle_directory_raises_when_the_payload_has_unexpected_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_get(*_args: object, **_kwargs: object) -> _FakeResponse:
        return _FakeResponse({"items": []})

    monkeypatch.setattr(requests, "get", fake_get)
    directory = HttpVehicleDirectory("http://vehiculos.local", timeout_seconds=1.0)

    with pytest.raises(ExternalServiceUnavailableError):
        directory.find_active("PICKUP_TRUCK", date(2026, 3, 1))


def test_unconfigured_directory_always_raises() -> None:
    directory = UnconfiguredDirectory("Vehiculos")

    with pytest.raises(ExternalServiceUnavailableError):
        directory.find_active("PICKUP_TRUCK", date(2026, 3, 1))

    with pytest.raises(ExternalServiceUnavailableError):
        directory.find_email("drv-1")


def test_stub_vehicle_directory_returns_copy_of_example_ids() -> None:
    directory = StubVehicleDirectory(("veh-1", "veh-2"))

    first = directory.find_active("PICKUP_TRUCK", date(2026, 3, 1))
    first.append("mutated")

    assert directory.find_active("VAN", date(2026, 3, 2)) == ["veh-1", "veh-2"]
